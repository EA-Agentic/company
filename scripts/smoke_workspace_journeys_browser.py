"""Production React journeys with a disposable Local API and real SQLite records.

The native ChatModelWorker runs once with an injected deterministic provider
response. No provider socket, user installation, deployment or external effect
is permitted. This is Local persistence/worker evidence, not live-model evidence.
"""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import signal
import socket
import subprocess
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlparse
from uuid import UUID, uuid4
from unittest.mock import patch

from smoke_workspace_recovery_browser import REPOSITORY, preview_origin, source_provenance

SCENARIOS = ((1366, 768, 'dark'), (390, 844, 'light'), (320, 740, 'dark'))
CHECKS = ('directory', 'workspace-home', 'keyless-task', 'task-restart',
          'assistant-saved', 'native-reply', 'conversation-restart')
FIXTURE_ID = 'workspace-local-journeys-v2'
WORKSPACE_NAME = 'Synthetic journey studio'
TASK_TITLE = 'Prepare the preview release notes'
TASK_RESULT = 'Record the verified scope and the remaining questions for the team.'
PROMPT = 'Summarize the preview checks and list what still needs review.'
REPLY = ('## Preview review\n\nThis deterministic test reply lists the next review step.\n\n'
         + '\n\n'.join(f'{index}. Confirm scope and timestamp for preview build {index}.' for index in range(1, 9))
         + '\n\nReference ' + ('r' * 84) + '\n\nReview complete: \u0628\u0631\u0631\u0633\u06cc 42.')
PROVIDER_URL = 'https://journey-provider.example/v1'
MODEL_ID = 'fixture/native-journey'
SYNTHETIC_CREDENTIAL = 'synthetic-journey-credential-not-a-real-key'


def require_uuid(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError('Expected a canonical generated UUID.')
    return value


def start_payload(quote):
    """The exact reply-only confirmation used by the current Assistant."""
    if not quote.get('ready') or quote.get('history_state') == 'unavailable' or quote.get('attachment_blocker'):
        raise ValueError('A current ready conversation quote is required.')
    return {'expected_capacity_revision': quote['capacity_revision'],
            'expected_price_revision': quote['price_revision'], 'output_tokens': quote['output_tokens'],
            'expected_context_sha256': quote['context_sha256'],
            'confirm_max_reservation_microusd': quote['max_reservation_microusd']}


class JourneyGuard:
    """Exact browser reads and four deliberate writes to a newly created scope."""
    def __init__(self, origin):
        self.origin = origin
        self.workspace_id = self.task_id = self.conversation_id = self.turn_id = None
        self.expected_start = None
        self.violations, self.requests = [], []

    def classify(self, method, url, body=None):
        parsed = urlparse(url)
        actual = (parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == 'https' else 80))
        if actual != preview_origin(self.origin) or parsed.username or parsed.password or parsed.params or parsed.fragment:
            raise ValueError('Only the exact loopback preview origin is permitted.')
        query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
        if any(len(values) != 1 for values in query.values()):
            raise ValueError('Repeated query keys are not part of this journey.')
        path = parsed.path
        prefix = f'/api/workspaces/{self.workspace_id}' if self.workspace_id else None
        if method == 'POST' and not query:
            if path == '/api/workspaces' and self.workspace_id is None:
                if body != {'name': WORKSPACE_NAME, 'description': '', 'blueprint_id': 'blank'}:
                    raise ValueError('Unexpected workspace creation payload.')
                return 'workspace'
            if prefix and path == prefix + '/manual-tasks' and self.task_id is None:
                require_uuid(body.get('request_id') if isinstance(body, dict) else None)
                expected = {'request_id': body['request_id'], 'title': TASK_TITLE, 'expected_result': TASK_RESULT,
                            'owner_agent_id': None, 'assign_to_self': True, 'priority': 'normal', 'due_on': None}
                if body != expected:
                    raise ValueError('Only the named human-owned manual task may be created.')
                return 'task'
            if prefix and path == prefix + '/assistant/requests' and self.conversation_id is None:
                require_uuid(body.get('request_id') if isinstance(body, dict) else None)
                if body != {'request_id': body['request_id'], 'content': PROMPT, 'attachments': []}:
                    raise ValueError('Only the named text-only Assistant request may be saved.')
                return 'assistant'
            if prefix and self.conversation_id and self.turn_id and path == (
                    prefix + f'/conversations/{self.conversation_id}/turns/{self.turn_id}/start'):
                if self.expected_start is None or body != self.expected_start:
                    raise ValueError('Model confirmation must match the current reply-only quote.')
                return 'start'
        if method != 'GET':
            raise ValueError('Write is outside this bounded journey.')
        if path in ('/api/auth/session', '/api/workspaces', '/api/blueprints') and not query:
            return 'api'
        if prefix and path.startswith(prefix + '/'):
            key = path[len(prefix) + 1:]
            reads = {'capabilities': ({},), 'missions': ({},), 'overview/resources': ({},),
                     'organization/agents': ({},), 'organization/teams': ({},), 'organization/relations': ({},),
                     'work-inbox': ({}, {'include_summary': ['true']}), 'work-tags': ({},), 'assistant/settings': ({},),
                     'projects': ({'include_archived': ['false']},), 'reviews': ({'offset': ['0']},),
                     'conversations': ({'assistant': ['true']},),
                     'action-readiness': ({'action': ['save_task']},)}
            if self.task_id:
                reads.update({f'manual-tasks/{self.task_id}': ({},),
                              f'manual-tasks/{self.task_id}/relationships': ({},),
                              f'work-inbox/{self.task_id}/tags': ({},),
                              f'tasks/{self.task_id}/discussion': ({},)})
            if self.conversation_id and self.turn_id:
                conversation = f'conversations/{self.conversation_id}'
                reads.update({conversation: ({},), conversation + '/messages': ({},),
                              conversation + '/turns': ({},),
                              conversation + '/readiness': ({'turn_id': [self.turn_id]},),
                              f'assistant/conversations/{self.conversation_id}/activity': ({},),
                              f'assistant/turns/{self.turn_id}/actions': ({},)})
                reads['action-readiness'] += ({'action': ['assistant_reply'],
                                                'conversation_id': [self.conversation_id],
                                                'turn_id': [self.turn_id]},)
            if key in reads and query in reads[key]:
                return 'api'
        if path.startswith('/api'):
            raise ValueError('API scope, route or query is outside this journey.')
        pages = {'/', '/workspaces/new'}
        if self.workspace_id:
            base = f'/workspaces/{self.workspace_id}'
            pages.update({base, base + '/overview', base + '/tasks', base + '/tasks/new', base + '/assistant'})
            if self.task_id:
                pages.add(base + '/tasks/' + self.task_id)
            if self.conversation_id:
                pages.add(base + '/assistant/' + self.conversation_id)
        asset = re.fullmatch(r'/assets/[A-Za-z0-9_.-]+\.(?:js|css|woff2|svg|png|webp|ico)', path)
        if query or not (path in pages or asset or path in ('/agentic-company.svg', '/favicon.ico')):
            raise ValueError('Page or asset is outside this journey.')
        return 'static'

    def observe_write(self, kind, result):
        if kind == 'workspace':
            self.workspace_id = require_uuid(result['id'])
        elif kind == 'task':
            if result['workspace_id'] != self.workspace_id:
                raise ValueError('Task receipt is outside the created workspace.')
            self.task_id = require_uuid(result['id'])
        elif kind == 'assistant':
            conversation, turn = result['conversation'], result['turn']
            if conversation['workspace_id'] != self.workspace_id or turn['conversation_id'] != conversation['id']:
                raise ValueError('Assistant receipt scope mismatch.')
            self.conversation_id, self.turn_id = require_uuid(conversation['id']), require_uuid(turn['id'])
        elif kind == 'start':
            if result['id'] != self.turn_id or result['conversation_id'] != self.conversation_id or result['state'] != 'queued':
                raise ValueError('Expected this exact saved turn to be queued.')
            require_uuid(result['run_id'])
            self.expected_start = None  # This scenario authorizes one start only.

    def route(self, route):
        request = route.request
        try:
            kind = self.classify(request.method, request.url,
                                 request.post_data_json if request.method == 'POST' else None)
            row = {'method': request.method, 'path': urlparse(request.url).path}
            self.requests.append(row)
            if kind in ('workspace', 'task', 'assistant', 'start'):
                # Forward to the real API via Vite, register its actual scope before
                # React can issue dependent reads, then return the unchanged response.
                response = route.fetch(max_redirects=0, max_retries=0)
                row['status'] = response.status
                if response.status not in (200, 201, 202):
                    raise ValueError('Local API rejected the intended journey write.')
                self.observe_write(kind, response.json())
                route.fulfill(response=response)
            else:
                route.continue_()
        except Exception as cause:
            self.violations.append({'method': request.method, 'path': urlparse(request.url).path,
                                    'reason': str(cause)})
            route.abort('blockedbyclient')


def isolated_environment(root):
    root = Path(root)
    home = root / 'home'
    home.mkdir(parents=True)
    user_config, global_config = root / 'empty-npm-user-config', root / 'empty-npm-global-config'
    user_config.touch()
    global_config.touch()
    # Only runtime paths survive. No installation settings, proxy, provider,
    # cloud credentials, cookies or user home configuration are inherited.
    environment = {name: os.environ[name] for name in ('PATH', 'LD_LIBRARY_PATH') if name in os.environ}
    environment.update(HOME=str(home), LANG='C.UTF-8', XDG_CONFIG_HOME=str(home / '.config'),
                       XDG_CACHE_HOME=str(home / '.cache'), NPM_CONFIG_USERCONFIG=str(user_config),
                       NPM_CONFIG_GLOBALCONFIG=str(global_config), AGENTIC_COMPANY_SECURITY_MODE='local',
                       AGENTIC_COMPANY_DB_BOOTSTRAP='true', DATABASE_URL=f'sqlite:///{root / "journey.db"}',
                       AGENTIC_COMPANY_PROVIDER_MASTER_KEY_FILE=str(root / 'provider.key'),
                       PLAYWRIGHT_BROWSERS_PATH=os.environ.get('PLAYWRIGHT_BROWSERS_PATH',
                           str(Path.home() / '.cache' / 'ms-playwright')))
    return environment


@contextmanager
def loopback_sockets(violations):
    """Fail before Python API/worker code can resolve or connect externally."""
    original_connect, original_connect_ex, original_dns = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def allowed(host):
        if host == 'localhost':
            return True
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return False

    def check(host):
        if not allowed(host):
            violations.append({'kind': 'python-network', 'host': str(host)})
            raise RuntimeError('External network is disabled for the Local journey.')

    def connect(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            check(address[0])
        return original_connect(sock, address)

    def connect_ex(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            check(address[0])
        return original_connect_ex(sock, address)

    def dns(host, *args, **kwargs):
        check(host)
        return original_dns(host, *args, **kwargs)

    with patch.object(socket.socket, 'connect', connect), patch.object(socket.socket, 'connect_ex', connect_ex), patch.object(socket, 'getaddrinfo', dns):
        yield


class LocalAPI:
    def __init__(self, root):
        self.root = Path(root)
        self.url = f'sqlite:///{self.root / "journey.db"}'
        self.server = self.thread = self.client = self.listener = None
        self.port = 0
        self.starts = 0

    def start(self):
        import httpx
        import uvicorn
        from agentic_company.main import create_app
        from agentic_company.oidc import SecuritySettings
        listener = self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(('127.0.0.1', self.port))
        self.port = listener.getsockname()[1]
        self.origin = f'http://127.0.0.1:{self.port}'
        self.server = uvicorn.Server(uvicorn.Config(create_app(self.url, security_settings=SecuritySettings()),
            host='127.0.0.1', port=self.port, log_config=None, access_log=False, log_level='error',
            timeout_graceful_shutdown=3))
        self.thread = threading.Thread(target=self.server.run, kwargs={'sockets': [listener]}, daemon=True)
        self.thread.start()
        self.client = httpx.Client(base_url=self.origin, timeout=10, trust_env=False)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if self.server.started:
                assert self.read('/api/health') == {'status': 'ok', 'scope': 'api-only'}
                self.starts += 1
                return
            if not self.thread.is_alive():
                break
            time.sleep(0.05)
        self.stop()
        raise RuntimeError('The disposable Local API did not start.')

    def request(self, method, path, body=None):
        if not path.startswith('/api/') or '://' in path:
            raise ValueError('Only explicit relative Local API paths are permitted.')
        response = self.client.request(method, path, json=body)
        if response.status_code not in (200, 201, 202):
            raise AssertionError(f'Local API {method} {path} returned {response.status_code}: {response.text}')
        return response.json()

    def read(self, path):
        return self.request('GET', path)

    def stop(self):
        if self.client:
            self.client.close()
            self.client = None
        if self.server:
            self.server.should_exit = True
        if self.thread:
            self.thread.join(8)
            if self.thread.is_alive():
                self.server.force_exit = True
                self.thread.join(2)
            if self.thread.is_alive():
                raise RuntimeError('The disposable Local API failed to stop.')
        if self.listener:
            self.listener.close()
            self.listener = None
        self.server = self.thread = None

    def restart(self):
        self.stop()
        self.start()


def configure_native_agent(api, workspace_id):
    base = f'/api/workspaces/{workspace_id}'
    agent = api.request('POST', base + '/organization/agents', {'name': 'Synthetic review assistant', 'role': 'Preview review'})
    connection = api.request('POST', base + '/model-connections', {'request_id': str(uuid4()),
        'name': 'Deterministic test transport', 'provider_kind': 'openai_compatible', 'transport': 'openai_chat',
        'base_url': PROVIDER_URL, 'api_key': SYNTHETIC_CREDENTIAL})
    connections = base + '/model-connections'
    model = api.request('POST', f"{connections}/{connection['id']}/models", {'request_id': str(uuid4()),
        'expected_connection_version': 1, 'name': 'Synthetic native reply', 'model_id': MODEL_ID,
        'reasoning_effort': 'medium', 'timeout_seconds': 30})
    api.request('PUT', connections + '/agent-bindings/' + agent['id'], {'expected_version': 0,
        'model_id': model['id'], 'expected_model_version': 1, 'expected_connection_version': 1})
    api.request('PUT', connections + '/budget-policy/current', {'expected_version': 0, 'limit_microusd': 1000000})
    model_path = f"{connections}/{connection['id']}/models/{model['id']}"
    expected = {'expected_revision': 0, 'expected_connection_version': 1, 'expected_model_version': 1}
    api.request('PUT', model_path + '/capacity', {**expected, 'context_tokens': 8192,
        'output_tokens': 256, 'source_kind': 'operator_contract'})
    api.request('PUT', model_path + '/pricing', {**expected, 'input_microusd_per_million': 1000000,
        'output_microusd_per_million': 1000000})
    api.request('PUT', base + '/assistant/settings', {'agent_id': agent['id'], 'expected_version': 0})
    return agent['id']


class DeterministicProvider:
    def __init__(self):
        self.calls = 0

    def __call__(self, base_url, api_key, payload, *, timeout_seconds):
        if (base_url != PROVIDER_URL or api_key != SYNTHETIC_CREDENTIAL or payload.get('model') != MODEL_ID
                or payload.get('tools') or timeout_seconds != 30 or self.calls):
            raise AssertionError('Unexpected provider fixture invocation.')
        if not any(PROMPT in str(message.get('content', '')) for message in payload['messages']):
            raise AssertionError('The saved user request is missing from the native context.')
        self.calls += 1
        return {'model': MODEL_ID, 'choices': [{'finish_reason': 'stop',
                'message': {'role': 'assistant', 'content': REPLY}}],
                'usage': {'prompt_tokens': 16, 'completion_tokens': 24, 'total_tokens': 40}}


class JourneyReport:
    def __init__(self, output):
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.current = None
        self.value = {'schema': 'agentic-company-local-journeys-v1', 'status': 'NOT_RUN',
            'started_at': datetime.now(timezone.utc).isoformat(), 'fixture_id': FIXTURE_ID,
            'evidence_class': 'production-react-real-local-api-sqlite-with-deterministic-provider',
            'mode': 'seeded', 'roles': ['local-operator'], 'entry_route': '/',
            'persistence': 'real disposable SQLite; reload and API restart',
            'provider_transport': 'in-process deterministic response; no provider HTTP request',
            'worker_mode': 'native ChatModelWorker.run_once; not the PostgreSQL worker service loop',
            'not_run': ['Live model provider', 'PostgreSQL', 'Real OIDC', 'Docker/restore',
                        'Human visual comparison', 'Representative-user acceptance'],
            'checks': [{'id': f'{width}x{height}-{theme}-{name}', 'name': name, 'status': 'NOT_RUN',
                        'browser': {'entry_route': '/', 'fixture_id': FIXTURE_ID, 'role': 'local-operator',
                                    'viewport': {'width': width, 'height': height, 'device_scale_factor': 1},
                                    'theme': theme, 'mode': 'seeded'}}
                       for width, height, theme in SCENARIOS for name in CHECKS],
            'screenshots': [], 'scenarios': [], 'runtime': {'python': platform.python_version()}}
        self.write()

    def write(self):
        rows = self.value['checks']
        self.value.update(passed=sum(row['status'] == 'PASS' for row in rows),
                          failed=sum(row['status'] == 'FAIL' for row in rows),
                          executed=sum(row['status'] in ('PASS', 'FAIL') for row in rows),
                          skipped=sum(row['status'] == 'NOT_RUN' for row in rows))
        temporary = self.output / 'report.json.tmp'
        temporary.write_text(json.dumps(self.value, indent=2) + '\n', encoding='utf-8')
        temporary.replace(self.output / 'report.json')

    def begin(self, width, height, theme, name):
        identity = f'{width}x{height}-{theme}-{name}'
        self.current = next(row for row in self.value['checks'] if row['id'] == identity)
        if self.current['status'] != 'NOT_RUN':
            raise ValueError('A named journey check cannot be repeated silently.')
        self.value['status'] = 'RUNNING'
        self.write()

    def passed(self):
        if self.current is None:
            raise ValueError('No current journey check.')
        self.current['status'] = 'PASS'
        self.current = None
        self.write()

    def screenshot(self, page, name):
        if self.current is None:
            raise ValueError('Capture must belong to a named journey check.')
        page.evaluate('async () => { await document.fonts.ready; window.scrollTo(0, 0); }')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), 'Page overflow'
        filename = self.current['id'] + '-' + name + '.png'
        page.screenshot(path=str(self.output / filename), full_page=False, animations='disabled')
        self.value['screenshots'].append({'file': filename, 'sha256': hashlib.sha256((self.output / filename).read_bytes()).hexdigest(),
            'check_ids': [self.current['id']], 'browser': {**self.current['browser'], 'route': urlparse(page.url).path}})
        self.write()

    def fail(self, cause):
        if self.current:
            self.current.update(status='FAIL', reason=str(cause))
        else:
            self.value['infrastructure_error'] = True
        self.value.update(status='FAIL' if self.value['status'] != 'NOT_RUN' else 'NOT_RUN', error=str(cause))
        self.write()

    def complete(self):
        if self.value.get('error') or any(row['status'] != 'PASS' for row in self.value['checks']):
            raise ValueError('An incomplete or failed journey cannot become PASS.')
        self.value.update(status='PASS', finished_at=datetime.now(timezone.utc).isoformat())
        self.write()


def stop_preview(process):
    # The npm parent can exit before its Vite child. Stop the owned process group
    # even when poll() already reports that the parent exited.
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=5)


@contextmanager
def preview_server(api, output, port):
    import httpx
    log_path = Path(output) / f'preview-{port}.log'
    with log_path.open('a', encoding='utf-8') as log:
        process = subprocess.Popen(['npm', '--prefix', 'apps/web', 'run', 'preview', '--',
            '--host', '127.0.0.1', '--port', str(port), '--strictPort'], cwd=REPOSITORY,
            env={**os.environ, 'VITE_API_PROXY_TARGET': api.origin}, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True)
        try:
            origin = f'http://127.0.0.1:{port}'
            with httpx.Client(timeout=1, trust_env=False) as client:
                for _ in range(100):
                    if process.poll() is not None:
                        raise RuntimeError('The loopback Vite preview exited during startup.')
                    try:
                        if client.get(origin + '/api/health').json() == {'status': 'ok', 'scope': 'api-only'}:
                            break
                    except (httpx.HTTPError, ValueError):
                        pass
                    time.sleep(0.1)
                else:
                    raise RuntimeError('The loopback Vite preview did not reach the disposable API.')
            yield origin
        finally:
            stop_preview(process)


def assert_task(api, guard):
    base = f'/api/workspaces/{guard.workspace_id}'
    task = api.read(base + '/manual-tasks/' + guard.task_id)
    assert (task['id'], task['workspace_id'], task['title'], task['expected_result'], task['state'],
            task['owner_type'], task['owner_is_current_user']) == (
            guard.task_id, guard.workspace_id, TASK_TITLE, TASK_RESULT, 'pending', 'human', True)
    assert api.read(base + '/organization/agents') == []
    assert api.read(base + '/model-connections') == []
    return task


def assistant_recovery(browser, expect, output, api, origin, guard, width, height, theme):
    """Intercept failure projections separately from the already verified real worker journey."""
    base = f'/api/workspaces/{guard.workspace_id}'
    thread = base + '/conversations/' + guard.conversation_id
    actions = base + '/assistant/turns/' + guard.turn_id + '/actions'
    url = origin + f'/workspaces/{guard.workspace_id}/assistant/{guard.conversation_id}'
    root = output / 'assistant-recovery' / f'{width}-{theme}'
    root.mkdir(exist_ok=True, parents=True)
    context = browser.new_context(viewport={'width': width, 'height': height}, color_scheme=theme,
                                  service_workers='block')
    page = context.new_page()
    page.set_default_timeout(10000)
    projected, errors, attempts, shots = {}, [], [], []
    run_path = thread + '/turns/' + guard.turn_id + '/run'
    stops = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    context.route_web_socket('**/*', lambda ws: (errors.append('Unexpected websocket'), ws.close()))
    context.route('**/*', lambda r: (errors.append('Unexpected popup'), r.abort('blockedbyclient')))

    def serve(route):
        req = route.request
        if req.method == 'POST' and req.url == origin + run_path + '/cancel':
            stops.append(req.url)
            projected[run_path].update(state='completed', turn_state='completed', can_cancel=False)
            return route.fulfill(status=409, json={'detail': 'Already completed'})
        if req.method == 'POST' and req.url == origin + actions + '/0':
            attempts.append(req.post_data_json)
            return route.fulfill(status=409, json={'detail': 'Proposal changed'})
        if req.method != 'GET':
            errors.append('Unexpected write')
            return route.abort('blockedbyclient')
        if req.url == origin + thread + '/messages?after=1':
            return route.fulfill(json={'items': [], 'next_cursor': None})
        for path, data in projected.items():
            if req.url == origin + path:
                if path == run_path and data is None:
                    return route.fulfill(status=503, json={'detail': 'Read interrupted'})
                return route.fulfill(json=data)
        guard.route(route)

    page.route('**/*', serve)

    def capture(label):
        assert not errors and not guard.violations, (errors, guard.violations)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
        page.screenshot(path=root / (label + '.png'), animations='disabled')
        shots.append({'id': label, 'route': page.url.removeprefix(origin)})

    try:
        projected[base + '/organization/agents'] = []
        projected[base + '/assistant/settings'] = {'agent_id': None, 'version': 0}
        projected[base + '/conversations?assistant=true'] = {'items': [], 'next_cursor': None}
        page.goto(origin + f'/workspaces/{guard.workspace_id}/assistant', wait_until='networkidle')
        draft = page.get_by_role('textbox', name='Message the Assistant', exact=True)
        draft.fill('Keep this draft until an agent is available.')
        expect(page.get_by_role('button', name='Save request', exact=True)).to_be_disabled()
        expect(page.locator('.assistant-composer')).to_contain_text('Enable an agent')
        capture('missing-agent')
        projected.clear()
        messages = api.read(thread + '/messages')
        projected[thread + '/messages'] = dict(messages, next_cursor=1)
        projected[actions] = {'items': [{'kind': 'create_task', 'index': 0, 'proposal_hash': 'a' * 64,
            'title': 'First proposal', 'expected_result': 'Initial version', 'target_id': None,
            'consultation': None, 'agent': None}]}
        page.goto(url, wait_until='networkidle')
        latest = page.get_by_role('button', name='View latest reply', exact=False)
        expect(page.get_by_text('Only part of this conversation', exact=False)).to_be_visible()
        expect(latest).to_have_count(0)
        more = page.get_by_role('button', name='Load more messages')
        more.scroll_into_view_if_needed()
        expect(page.locator('.assistant-status-trigger')).to_contain_text('History partially loaded')
        capture('partial')
        more.press('Enter')
        expect(latest).to_be_visible()
        projected.pop(thread + '/messages')
        proposal = page.locator('.assistant-proposals')
        expect(proposal).to_contain_text('Creating this task will assign it to you')
        expect(proposal.get_by_role('link', name='Open saved task')).to_have_count(0)
        draft.fill('Retain this note while refreshing actions.')
        proposal.get_by_role('button', name='Create task', exact=True).press('Enter')
        refresh = proposal.get_by_role('button', name='Refresh actions')
        expect(refresh).to_be_focused()
        expect(proposal).not_to_contain_text('First proposal')
        expect(proposal.get_by_role('button', name='Create task', exact=True)).to_have_count(0)
        capture('conflict')
        projected[actions]['items'][0].update(title='Updated proposal', proposal_hash='b' * 64)
        refresh.press('Enter')
        expect(proposal).to_contain_text('Updated proposal')
        expect(draft).to_have_value('Retain this note while refreshing actions.')
        proposal.scroll_into_view_if_needed()
        capture('refreshed')
        projected['/api/workspaces'] = [dict(item, archived_at='2026-01-01T00:00:00Z')
                                        for item in api.read('/api/workspaces')]
        page.reload(wait_until='networkidle')
        expect(proposal).to_contain_text('Updated proposal')
        expect(proposal.get_by_role('button', name='Create task')).to_have_count(0)
        expect(draft).to_be_disabled()
        capture('archived')
        projected[run_path] = {'id': api.read(run_path)['id'], 'state': 'queued', 'turn_state': 'queued',
                               'usage_steps': [], 'tool_calls': [], 'blocked_reason': '',
                               'can_pause': True, 'can_cancel': True}
        projected[run_path + '/events'] = {'items': [], 'next_cursor': None, 'history_complete': False}
        archived_panel = page.locator('.run-inspection')
        archived_panel.locator('summary').press('Enter')
        expect(archived_panel).to_contain_text('Waiting for the worker')
        expect(archived_panel.get_by_role('button', name='Cancel queued run')).to_have_count(0)
        expect(archived_panel.get_by_role('button', name='Pause queued run')).to_have_count(0)
        capture('archived-controls')
        projected.pop('/api/workspaces')
        projected[actions]['items'][0]['target_id'] = guard.task_id
        page.reload(wait_until='networkidle')
        saved = proposal.get_by_role('link', name='Open saved task')
        expect(saved).to_have_attribute('href', f'/workspaces/{guard.workspace_id}/tasks/{guard.task_id}')
        saved.scroll_into_view_if_needed()
        capture('saved-link')
        # Separate recorded Run snapshots from the live Local turn. No control request
        # can reach the Local service, including a cancel racing completion.
        baseline = api.read(run_path)
        assert baseline['state'] == 'completed' and not baseline['can_cancel'] and not baseline['can_pause']
        actual_events = api.read(run_path + '/events')
        assert actual_events['items'] and actual_events['items'][-1]['state'] == 'completed'
        assert actual_events['items'][-1]['run_version'] > 0
        (root / 'run-api.json').write_text(json.dumps({
            'run_id': baseline['id'], 'state': baseline['state'], 'can_cancel': baseline['can_cancel'],
            'can_pause': baseline['can_pause'], 'last_recorded_state': actual_events['items'][-1]['state'],
            'version': actual_events['items'][-1]['run_version']}))
        projected[run_path + '/events'] = {'items': [], 'next_cursor': None, 'history_complete': False}
        projected[run_path] = {'id': baseline['id'], 'state': 'queued', 'turn_state': 'queued',
                               'usage_steps': [], 'tool_calls': [], 'blocked_reason': ''}
        details = page.locator('.run-inspection')
        queued_snapshot = projected[run_path]
        projected[run_path] = None
        details.locator('summary').press('Enter')
        expect(details.get_by_role('alert')).to_contain_text('503')
        projected[run_path] = queued_snapshot
        details.get_by_role('button', name='Refresh run details').press('Enter')
        refresh_run = details.get_by_role('button', name='Refresh run details')
        cancel = details.get_by_role('button', name='Cancel queued run')
        expect(details).to_contain_text('Waiting for the worker')
        expect(cancel).to_have_count(0)
        expect(details).to_contain_text('history is incomplete')
        projected[run_path]['can_cancel'] = True
        refresh_run.press('Enter')
        expect(cancel).to_be_enabled()
        cancel.press('Enter')
        expect(details).to_contain_text('Run completed.')
        expect(cancel).to_have_count(0)
        expect(details.get_by_role('alert')).to_be_visible()
        assert len(stops) == 1
        capture('cancel-race')
        projected[run_path].update(state='dispatching', can_cancel=True)
        refresh_run.press('Enter')
        expect(details).to_contain_text('A provider call may already have been sent')
        stop = details.get_by_role('button', name='Cancel after current call')
        expect(stop).to_be_enabled()
        projected[run_path] = None
        refresh_run.press('Enter')
        expect(details.get_by_role('alert')).to_contain_text('503')
        expect(stop).to_be_disabled()
        capture('disconnected')
        projected[run_path] = {'id': baseline['id'], 'state': 'unknown', 'turn_state': 'unknown',
                               'usage_steps': [], 'tool_calls': [], 'blocked_reason': 'PROVIDER_OUTCOME_UNKNOWN'}
        refresh_run.press('Enter')
        expect(details).to_contain_text('Outcome unknown')
        expect(stop).to_have_count(0)
        expect(details.get_by_role('alert')).to_have_count(0)
        capture('unknown')
        projected[run_path].update(state='cancelled', turn_state='blocked', blocked_reason='RUN_CANCELLED')
        refresh_run.press('Enter')
        expect(details).to_contain_text('Earlier calls may still have incurred usage')
        assert len(stops) == 1
        capture('cancelled')
        rid = baseline['id']
        projected[run_path + '/history'] = {
            'schema_version': 1, 'current_run_id': rid, 'historical_only': True,
            'attempts': [{'id': rid, 'state': 'cancelled', 'version': 2, 'model_calls': [],
                          'configuration_sha256': 'a' * 64, 'historical_only': True,
                          'recording': {'reproduction_blockers': ['inputs_unavailable'], 'fork_available': False}}]}
        projected[run_path + '/history/' + rid + '/events'] = {
            'historical_only': True, 'run_id': rid, 'next_cursor': None, 'history_complete': True,
            'items': [{'cursor': i, 'run_id': rid, 'run_version': i, 'state': state,
                       'occurred_at': '2026-01-01T00:00:00Z'} for i, state in enumerate(['queued', 'cancelled'], 1)]}
        # An incomplete history envelope must not expose unrelated attempts.
        attempts_panel = details.get_by_role('region', name='Recorded Run attempts')
        load_attempts = attempts_panel.get_by_role('button', name='Load recorded attempts')
        read_events = details.get_by_role('button', name='Read state events')
        load_attempts.press('Enter')
        expect(details).to_contain_text('Current Run changed. Refresh Run details first.')
        expect(read_events).to_have_count(0)
        history = projected[run_path + '/history']
        history.update(replay_available=False, reproduction_available=False)
        history['attempts'][0].update(replay_available=False, reproduction_available=False)
        load_attempts.press('Enter')
        read_events.press('Enter')
        replay = details.get_by_role('group', name='Read-only replay')
        expect(replay).to_contain_text('1 of 2 on this page · queued')
        replay.get_by_role('button', name='Next step').press('Enter')
        expect(replay).to_contain_text('2 of 2 on this page · cancelled')
        expect(replay.get_by_role('button', name='Next step')).to_be_disabled()
        replay.get_by_role('button', name='Previous step').press('Enter')
        expect(replay).to_contain_text('1 of 2 on this page · queued')
        assert len(stops) == 1
        capture('read-only-replay')
        events_path = run_path + '/history/' + rid + '/events'
        full = projected[events_path]
        projected[events_path] = dict(full, items=full['items'][:1], next_cursor=1)
        projected[events_path + '?after=1'] = dict(full, items=full['items'][1:])
        read_events.press('Enter')
        expect(replay).to_contain_text('1 of 1 on this page · queued')
        attempts_panel.get_by_role('button', name='Next events', exact=True).press('Enter')
        expect(replay).to_contain_text('1 of 1 on this page · cancelled')
        attempts_panel.get_by_role('button', name='Previous events', exact=True).press('Enter')
        expect(replay).to_contain_text('1 of 1 on this page · queued')
        assert len(stops) == 1
        projected[events_path] = dict(full, items=[full['items'][0], dict(full['items'][1], state='completed')])
        read_events.press('Enter')
        expect(attempts_panel).to_contain_text('Recorded events unavailable.')
        expect(replay).to_have_count(0)
        projected[events_path] = full
        details.locator('summary').first.press('Enter')
        turns = api.read(thread + '/turns')
        turns['items'][0].update(response_available=False, response_text=None, blocked_reason='REFERENCE_INVALID')
        projected[thread + '/turns'] = turns
        page.reload(wait_until='networkidle')
        expect(page.locator('.conversation-transcript')).to_contain_text('the reply was withheld')
        expect(page.locator('.conversation-response-text')).to_have_count(0)
        expect(latest).to_have_count(0)
        expect(proposal).to_have_count(0)
        expect(page.locator('.assistant-status-trigger')).to_contain_text('Check response status')
        capture('unavailable')
        projected[base + '/capabilities'] = dict(api.read(base + '/capabilities'), role='viewer',
                                                edit=False, manage=False, review=False, operations=[])
        page.reload(wait_until='networkidle')
        expect(page.get_by_text('Editor access is required to send a request.')).to_be_visible()
        expect(page.locator('.assistant-send')).to_have_count(0)
        capture('viewer')
        assert attempts == [{'proposal_hash': 'a' * 64}], attempts
        (root / 'result.json').write_text(json.dumps({'mode': 'intercepted', 'captures': shots,
            'viewport': [width, height], 'theme': theme, 'forwarded_writes': 0, 'conflicts': 1}))
    except Exception:
        if not page.is_closed():
            page.screenshot(path=root / 'failure.png')
        raise
    finally:
        context.close()


def browser_scenario(browser, expect, report, api, origin, width, height, theme):
    guard, errors, responses = JourneyGuard(origin), [], []
    context = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=1,
                                  color_scheme=theme, service_workers='block')
    page = context.new_page()
    page.set_default_timeout(15000)
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('response', lambda response: responses.append({'status': response.status, 'path': urlparse(response.url).path})
            if '/api/' in response.url and response.status >= 400 else None)
    context.route('**/*', lambda route: (guard.violations.append({'reason': 'Unconfigured popup or worker request'}), route.abort('blockedbyclient')))
    page.route('**/*', guard.route)
    context.route_web_socket('**/*', lambda connection: (guard.violations.append({'reason': 'Unexpected WebSocket'}), connection.close(code=1008)))
    provider = DeterministicProvider()
    worker = None
    receipt = {'viewport': {'width': width, 'height': height}, 'theme': theme, 'entry_route': '/', 'role': 'local-operator'}
    report.value['scenarios'].append(receipt)

    def healthy():
        assert not guard.violations and not errors and not responses, (guard.violations, errors, responses)

    def capture(name):
        healthy()
        report.screenshot(page, name)
        healthy()

    try:
        report.begin(width, height, theme, 'directory')
        page.goto(origin + '/', wait_until='networkidle')
        expect(page.get_by_role('heading', name='Your workspaces', exact=True)).to_be_visible()
        expect(page.get_by_role('button', name='Create your first workspace', exact=True)).to_be_enabled()
        capture('entry')
        report.passed()

        report.begin(width, height, theme, 'workspace-home')
        page.get_by_role('button', name='Create your first workspace', exact=True).click()
        expect(page).to_have_url(origin + '/workspaces/new')
        page.get_by_label('Workspace name', exact=True).fill(WORKSPACE_NAME)
        page.get_by_role('button', name='Create workspace →', exact=True).click()
        expect(page.get_by_role('heading', name='Let’s move work forward.', exact=True)).to_be_visible()
        assert guard.workspace_id
        base = f'/api/workspaces/{guard.workspace_id}'
        home = origin + f'/workspaces/{guard.workspace_id}/overview'
        assert api.read('/api/workspaces')[0]['id'] == guard.workspace_id
        capture('home')
        report.passed()

        report.begin(width, height, theme, 'keyless-task')
        page.get_by_role('link', name='Create a task', exact=True).click()
        expect(page).to_have_url(origin + f'/workspaces/{guard.workspace_id}/tasks/new')
        page.get_by_label('Task title', exact=True).fill(TASK_TITLE)
        page.get_by_label('Expected result', exact=True).fill(TASK_RESULT)
        # These native selects live inside their labels. Playwright's label
        # text includes the option text, so anchor the human label prefix.
        page.locator('.manual-task-create').get_by_label(re.compile(r'^Owner\b')).select_option('self')
        page.get_by_role('button', name='Create task', exact=True).click()
        expect(page.get_by_role('heading', name=TASK_TITLE, exact=True)).to_be_visible()
        assert guard.task_id
        task_url = origin + f'/workspaces/{guard.workspace_id}/tasks/{guard.task_id}'
        expect(page).to_have_url(task_url)
        assert_task(api, guard)
        expect(page.get_by_role('button', name='Start manual work', exact=True)).to_be_enabled()
        capture('created-task')
        report.passed()

        report.begin(width, height, theme, 'task-restart')
        page.reload(wait_until='networkidle')
        expect(page.get_by_role('heading', name=TASK_TITLE, exact=True)).to_be_visible()
        page.goto('about:blank')  # Stop page reads while the disposable process is restarted.
        api.restart()
        assert_task(api, guard)
        page.goto(task_url, wait_until='networkidle')
        expect(page.get_by_role('heading', name=TASK_TITLE, exact=True)).to_be_visible()
        expect(page.get_by_label('Standalone tasks', exact=True)
               .get_by_text(TASK_RESULT, exact=True)).to_be_visible()
        capture('task-after-api-restart')
        report.passed()

        report.begin(width, height, theme, 'assistant-saved')
        agent_id = configure_native_agent(api, guard.workspace_id)
        page.goto(home, wait_until='networkidle')
        page.get_by_role('textbox', name='Ask the Assistant', exact=True).fill(PROMPT)
        page.get_by_role('button', name='Continue in Assistant', exact=True).click()
        expect(page.get_by_role('textbox', name='Message the Assistant', exact=True)).to_have_value(PROMPT)
        submit = page.get_by_role('button', name='Save request', exact=True)
        expect(submit).to_be_enabled()
        receipt['submit_contrast'] = {}
        for state in ('default', 'hover'):
            if state == 'hover':
                submit.hover()
            else:
                page.mouse.move(0, 0)
            ratio = submit.evaluate("""async button => {
                const style = getComputedStyle(button);
                await Promise.all(button.getAnimations().filter(anim => anim instanceof CSSTransition).map(anim => anim.finished.catch(() => {})));
                const ctx = document.createElement('canvas').getContext('2d');
                function luminance(color) {
                    ctx.clearRect(0, 0, 1, 1);
                    ctx.fillStyle = color;
                    ctx.fillRect(0, 0, 1, 1);
                    const rgba = ctx.getImageData(0, 0, 1, 1).data;
                    if (rgba[3] !== 255) throw Error('Expected an opaque action color');
                    const [r, g, b] = Array.from(rgba, v => {
                        const x = v / 255;
                        return x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4;
                    });
                    return .2126 * r + .7152 * g + .0722 * b;
                }
                const a = luminance(style.color), b = luminance(style.backgroundColor);
                return (Math.max(a,b) + .05) / (Math.min(a,b) + .05);
            }""")
            receipt['submit_contrast'][state] = round(ratio, 2)
            assert ratio >= 4.5, (theme, width, state, ratio)
        submit.click()
        expect(page.get_by_role('button', name='Confirm model request', exact=True)).to_be_visible()
        expect(page.get_by_role('region', name='Assistant action readiness')).to_contain_text('Ready to continue')
        assert guard.conversation_id and guard.turn_id
        conversation = base + '/conversations/' + guard.conversation_id
        conversation_url = origin + f'/workspaces/{guard.workspace_id}/assistant/{guard.conversation_id}'
        expect(page).to_have_url(conversation_url)
        saved = api.read(conversation)
        assert saved['agent_id'] == agent_id and saved['assistant_mode'] and saved['visibility'] == 'private'
        assert api.read(conversation + '/turns')['items'][0]['run_id'] is None and provider.calls == 0
        page.get_by_role('region', name='Model request', exact=True).get_by_label(
            re.compile(r'^After the Assistant replies')).select_option('none')
        capture('saved-request-with-quote')
        report.passed()

        report.begin(width, height, theme, 'native-reply')
        quote = api.read(conversation + '/readiness?turn_id=' + guard.turn_id)
        guard.expected_start = start_payload(quote)
        start_path = conversation + '/turns/' + guard.turn_id + '/start'
        with page.expect_response(lambda response: urlparse(response.url).path == start_path and response.request.method == 'POST'):
            page.get_by_role('button', name='Confirm model request', exact=True).click()
        from agentic_company.chat_model_worker import ChatModelWorker
        from agentic_company.conversation_context import ConversationAuthoritySettings
        worker = ChatModelWorker(api.url, ConversationAuthoritySettings('local'), send=provider)
        assert worker.run_once() is True and provider.calls == 1
        assert worker.run_once() is False and provider.calls == 1
        page.get_by_role('button', name='Refresh responses', exact=True).click()
        expect(page.locator('.conversation-response-text')).to_contain_text('This deterministic test reply')
        turn = api.read(conversation + '/turns')['items'][0]
        assert turn['id'] == guard.turn_id and turn['state'] == 'completed' and turn['response_text'] == REPLY
        run = api.read(conversation + '/turns/' + guard.turn_id + '/run')
        assert run['state'] == 'completed'
        assert api.read(base + '/missions') == []
        assert len(api.read(base + '/manual-tasks')['items']) == 1
        capture('native-worker-reply')
        composer = page.get_by_role('textbox', name='Message the Assistant', exact=True)
        draft = 'Keep this unsent question while reading the reply.'
        composer.fill(draft)
        latest = page.get_by_role('button', name='View latest reply')
        response = page.locator('.conversation-agent-response')
        latest.press('Enter')
        expect(response).to_be_focused()
        expect(response).to_contain_text('Review complete:')
        response.press('Escape')
        expect(composer).to_be_focused()
        expect(composer).to_have_value(draft)
        latest.press('Enter')
        back = page.get_by_role('button', name='Back to message', exact=True)
        back.scroll_into_view_if_needed()
        expect(back).to_be_in_viewport()
        capture('end-of-reply')
        back.press('Enter')
        expect(composer).to_be_focused()
        expect(composer).to_be_in_viewport()
        expect(composer).to_have_value(draft)
        composer.fill('')
        assert provider.calls == 1
        report.passed()

        report.begin(width, height, theme, 'conversation-restart')
        page.reload(wait_until='networkidle')
        expect(page.locator('.conversation-response-text')).to_contain_text('This deterministic test reply')
        page.goto('about:blank')
        worker.engine.dispose()
        worker = None
        api.restart()
        assert api.read(conversation + '/turns')['items'][0]['response_text'] == REPLY
        assert api.read(base + '/manual-tasks/' + guard.task_id)['title'] == TASK_TITLE
        page.goto(conversation_url, wait_until='networkidle')
        expect(page.locator('.conversation-response-text')).to_contain_text('This deterministic test reply')
        expect(page.get_by_role('button', name='Confirm model request', exact=True)).to_have_count(0)
        capture('conversation-after-api-restart')
        writes = [row for row in guard.requests if row['method'] == 'POST']
        assert [row['path'] for row in writes] == ['/api/workspaces', base + '/manual-tasks', base + '/assistant/requests', start_path]
        receipt.update(workspace_id=guard.workspace_id, task_id=guard.task_id, conversation_id=guard.conversation_id,
            turn_id=guard.turn_id, api_starts=api.starts, deterministic_provider_calls=provider.calls,
            live_provider_calls=0, browser_writes=writes, api_reads=sum(row['method'] == 'GET' and row['path'].startswith('/api/') for row in guard.requests))
        context.close()
        healthy()
        report.passed()
        for appearance in ('light', 'dark'):
            assistant_recovery(browser, expect, report.output, api, origin, guard, width, height, appearance)
        healthy()
    except Exception:
        if not page.is_closed() and report.current:
            try:
                report.screenshot(page, 'failure')
            except Exception:
                pass
        raise
    finally:
        if worker:
            worker.engine.dispose()
        context.close()
        receipt.update(unexpected_requests=guard.violations, page_errors=errors, api_errors=responses)
        report.write()


def run(args):
    report = JourneyReport(args.output)
    try:
        report.value['source'] = source_provenance()
        report.value['fixture_sha256'] = hashlib.sha256(json.dumps(
            [FIXTURE_ID, SCENARIOS, WORKSPACE_NAME, TASK_TITLE, TASK_RESULT, PROMPT, REPLY, MODEL_ID], sort_keys=True).encode()).hexdigest()
        report.write()
        if args.initialize_only:
            return report.value
        from cryptography.fernet import Fernet
        from playwright.sync_api import expect, sync_playwright
        report.value['runtime'].update(playwright=importlib.metadata.version('playwright'),
            node=subprocess.check_output(['node', '--version'], text=True, timeout=10).strip(),
            api_dependencies={name: importlib.metadata.version(name) for name in ('fastapi', 'uvicorn', 'sqlalchemy')})
        for width, height, theme in SCENARIOS:
            with tempfile.TemporaryDirectory(prefix='agentic-local-journey-') as temporary:
                root = Path(temporary)
                key = root / 'provider.key'
                key.write_bytes(Fernet.generate_key())
                key.chmod(0o600)
                violations = []
                with patch.dict(os.environ, isolated_environment(root), clear=True), loopback_sockets(violations):
                    api = LocalAPI(root)
                    try:
                        api.start()
                        with preview_server(api, report.output, args.port) as origin, sync_playwright() as p:
                            browser = p.chromium.launch(headless=True, executable_path=args.chrome)
                            try:
                                report.value['runtime'].update(browser=browser.version, browser_executable=args.chrome or p.chromium.executable_path)
                                browser_scenario(browser, expect, report, api, origin, width, height, theme)
                            finally:
                                browser.close()
                    finally:
                        api.stop()
                    assert not violations, violations
        report.complete()
        print(json.dumps({key: report.value[key] for key in ('status', 'passed', 'failed', 'executed', 'skipped')}))
        return report.value
    except Exception as cause:
        report.fail(cause)
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    parser.add_argument('--chrome', help='Use an installed Chromium executable for the isolated fixture.')
    parser.add_argument('--port', type=int, default=5174)
    parser.add_argument('--initialize-only', action='store_true')
    run(parser.parse_args())
