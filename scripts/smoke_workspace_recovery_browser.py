"""Read-only, intercepted browser checks for the workspace design recovery.

Exercises the built React app through its normal routes. This is synthetic UI
evidence, not an API, provider, permission-enforcement or release acceptance test.
All unexpected API routes and every attempted mutation fail the run.
"""
import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ux1_responsive_fixtures import MISSION, PROJECT, TASK, install, records_for

WORKSPACE = '12345678-1234-4123-8123-123456789abc'
SECOND_PROJECT = '00000000-0000-4000-8000-000000005120'
MANUAL_TASK = '00000000-0000-4000-8000-000000005121'
SECOND_MISSION = '00000000-0000-4000-8000-000000005122'
SECOND_TASK = '00000000-0000-4000-8000-000000005123'
REPORT = '00000000-0000-4000-8000-000000005124'
PLAN = 'a' * 64
VIEWPORTS = ((1366, 768), (1440, 900), (1024, 768), (390, 900), (320, 900))
APPEARANCES = ('dark', 'light')
CHECKS = ('component-sheet', 'navigation', 'home', 'home-partial-failure', 'home-empty', 'command-menu', 'handoff', 'work-filter', 'work-empty-search', 'work-pagination', 'work', 'work-board', 'work-recovery', 'mission-results', 'mission', 'access-failure')
FIXTURE_ID = 'workspace-recovery-v3'
REPOSITORY = Path(__file__).resolve().parents[1]
NOT_RUN = ['Persisted manual task creation', 'Configured native conversation', 'Live API mutations',
    'Model-provider execution', 'Real OIDC', 'Docker/restore', 'Real browser zoom',
    'Human visual comparison', 'User acceptance']


def preview_origin(value):
    parsed = urlparse(value)
    if (parsed.scheme not in ('http', 'https') or parsed.hostname not in ('127.0.0.1', 'localhost', '::1')
            or parsed.username is not None or parsed.password is not None or parsed.path not in ('', '/')
            or parsed.params or parsed.query or parsed.fragment):
        raise ValueError('Use a loopback HTTP preview origin without credentials, path, query or fragment.')
    return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == 'https' else 80)


def request_kind(method, url, base_url, records):
    """Allow only this scenario's exact origin, read routes and query values."""
    expected_origin = preview_origin(base_url)
    parsed = urlparse(url)
    origin = (parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == 'https' else 80))
    if method != 'GET':
        raise ValueError('Mutations and non-GET requests are outside this read-only fixture.')
    if origin != expected_origin or parsed.username is not None or parsed.password is not None:
        raise ValueError('Request origin is outside the loopback preview.')
    if parsed.params or parsed.fragment:
        raise ValueError('Unexpected URL parameters or fragment.')
    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
    if any(len(values) != 1 for values in query.values()):
        raise ValueError('Repeated query parameters are outside this fixture.')
    path = parsed.path
    if path in ('/api/auth/session', '/api/workspaces', '/api/blueprints'):
        if query:
            raise ValueError('Unexpected query on a global fixture read.')
        return 'api'
    prefix = f'/api/workspaces/{WORKSPACE}/'
    if path == f'/api/workspaces/{WORKSPACE}' and not query and records.get('_command_check'):
        return 'command-workspace'
    if path.startswith('/api'):
        if not path.startswith(prefix) or path[len(prefix):] not in records:
            raise ValueError('API route is outside the configured workspace fixture.')
        key = path[len(prefix):]
        allowed = {
            'projects': ({'include_archived': ['false']},),
            'reviews': ({'offset': ['0']},),
            'conversations': ({'assistant': ['true']},),
            'work-inbox': ({}, {'owner': ['mine']}, {'include_summary': ['true']},
                           {'owner': ['mine'], 'include_summary': ['true']},
                           {'q': ['no-such-task'], 'include_summary': ['true']},
                           {'q': ['notes'], 'include_summary': ['true']},
                           {'q': ['notes'], 'after': ['notes-page-two']}),
        }.get(key, ({},))
        if query not in allowed:
            raise ValueError('API query is outside the configured scenario.')
        return 'work-inbox' if key == 'work-inbox' else 'api'
    navigation = {'/', '/__design/components', f'/workspaces/{WORKSPACE}/overview', f'/workspaces/{WORKSPACE}/assistant',
        f'/workspaces/{WORKSPACE}/tasks', f'/workspaces/{WORKSPACE}/team', f'/workspaces/{WORKSPACE}/knowledge',
        f'/workspaces/{WORKSPACE}/missions/{MISSION}'}
    asset = re.fullmatch(r'/assets/[A-Za-z0-9_.-]+\.(?:js|css|woff2|svg|png|webp|ico)', path)
    if query or not (path in navigation or asset or path in ('/agentic-company.svg', '/favicon.ico')):
        raise ValueError('Request is not a configured page or production asset.')
    return 'static'


def reject_route(route, unexpected, reason):
    unexpected.append({'method': route.request.method, 'url': route.request.url, 'reason': reason})
    route.abort('blockedbyclient')


def work_summary_fixture(items, owner):
    """Return a bounded summary for the exact synthetic Work fixture selection."""
    columns = {'todo': 0, 'progress': 0, 'review': 0, 'attention': 0, 'outcomes': 0}
    states, agents = {}, {}
    for item in items:
        state = item.get('state', 'unknown')
        states[state] = states.get(state, 0) + 1
        column = {'pending': 'todo', 'active': 'progress', 'human_in_progress': 'progress',
                  'review_ready': 'review', 'reviewed': 'outcomes', 'human_reported_done': 'outcomes',
                  'needs_changes': 'attention', 'blocked': 'attention'}.get(state, 'attention')
        qa = item.get('functional_qa') or {}
        if qa.get('state') in ('functional_qa_ready_for_independent_review', 'functional_qa_failed'):
            column = 'review'
        elif qa.get('state') and qa.get('state') not in ('review_accepted', 'queued', 'leased'):
            column = 'attention'
        columns[column] += 1
        agent_id = item.get('owner_agent_id') if item.get('owner_type') == 'agent' else None
        if agent_id:
            entry = agents.setdefault(agent_id, {'task_count': 0, 'board_counts': dict.fromkeys(columns, 0)})
            entry['task_count'] += 1
            entry['board_counts'][column] += 1
    zero_runs = {'queued': 0, 'dispatching': 0, 'unknown': 0, 'completed': 0,
                 'cancelled': 0, 'other': 0, 'admitted': 0, 'running': 0}
    agent_rows = [{'agent_id': agent_id, 'enabled': True, **values, 'model_run_counts': dict(zero_runs)}
                  for agent_id, values in sorted(agents.items())]
    qa_states = {}
    for item in items:
        qa_state = (item.get('functional_qa') or {}).get('state')
        if qa_state:
            qa_states[qa_state] = qa_states.get(qa_state, 0) + 1
    run_states = {'queued': 0, 'dispatching': 0, 'unknown': 0, 'completed': 0, 'cancelled': 0, 'other': 0}
    return {
        'schema_version': 1,
        'scope': {'workspace_id': WORKSPACE, 'filters': {'kind': None, 'owner': owner, 'attention': None,
                  'project_id': None, 'tag': None, 'q': None}, 'kind': 'filtered_first_page_scan'},
        'observed_at': '2026-01-01T00:00:00Z', 'scan_limit': 200, 'scanned_count': len(items),
        'matched_count': len(items), 'complete': True, 'total': len(items),
        'board_counts': columns, 'business_state_counts': dict(sorted(states.items())),
        'qa_state_counts': dict(sorted(qa_states.items())), 'waiting_decisions': columns['review'],
        'blocked_work': states.get('blocked', 0) + states.get('needs_changes', 0),
        'unverified_reports': qa_states.get('functional_qa_ready_for_independent_review', 0) + qa_states.get('functional_qa_failed', 0),
        'recorded_outcomes': {'advice_reviewed': states.get('reviewed', 0),
                              'manual_completion_reported': states.get('human_reported_done', 0)},
        'assigned_agent_profiles': agent_rows,
        'model_runs': {'available': True, 'scope': 'actor_owned_conversations_for_agents_in_filtered_work',
                       'state_counts': run_states, 'admitted': 0, 'running': 0},
    }


def guard_route(route, base_url, records, unexpected):
    try:
        kind = request_kind(route.request.method, route.request.url, base_url, records)
    except ValueError as cause:
        reject_route(route, unexpected, str(cause))
        return
    if kind == 'command-workspace':
        route.fulfill(json={'id': WORKSPACE, 'name': 'Sample studio', 'archived_at': None,
                            'blueprint_id': 'fixture-company', 'created_at': '2026-01-01T00:00:00Z'})
        return
    if kind == 'api' and records.get('_archived') and urlparse(route.request.url).path == '/api/workspaces':
        route.fulfill(json=[{'id': WORKSPACE, 'name': 'Sample studio', 'description': 'Archived fixture',
                             'blueprint_id': 'fixture-company', 'created_at': '2026-01-01T00:00:00Z',
                             'archived_at': '2026-01-02T00:00:00Z'}])
        return
    if kind == 'work-inbox':
        query = parse_qs(urlparse(route.request.url).query)
        values = records['work-inbox']['items']
        owner = 'mine' if query.get('owner') == ['mine'] else None
        if owner == 'mine':
            values = [item for item in values if item['owner_is_current_user']]
        term = query.get('q', [None])[0]
        if term:
            values = [item for item in values if term in item['title'].casefold()]
        offset = 1 if 'after' in query else 0
        if offset and records.pop('_fail_next_page', False):
            route.fulfill(status=503, json={'detail': 'Synthetic temporary page failure'})
            return
        more = term == 'notes' and not offset and len(values) > 1
        payload = {'items': values[:1] if more else values[offset:],
                   'next_cursor': 'notes-page-two' if more else None}
        if query.get('include_summary') == ['true']:
            payload['summary'] = work_summary_fixture(values, owner)
            payload['summary']['scope']['filters']['q'] = term
        route.fulfill(json=payload)
    elif kind == 'api':
        route.fallback()  # The existing strict API fixture answers the allowed read.
    else:
        route.continue_()


def source_provenance(root=REPOSITORY, environment=None):
    environment = os.environ if environment is None else environment

    def git(*arguments):
        return subprocess.check_output(['git', '-C', str(root), *arguments], text=True,
            stderr=subprocess.PIPE, timeout=10).strip()

    tested = git('rev-parse', 'HEAD')
    tree = git('rev-parse', 'HEAD^{tree}')
    submitted = environment.get('UX_SUBMITTED_SHA') or tested
    expected = environment.get('GITHUB_SHA') or tested
    if not all(re.fullmatch('[0-9a-f]{40}', value) for value in (tested, tree, submitted, expected)):
        raise ValueError('Source provenance requires full commit and tree SHAs.')
    if tested != expected:
        raise ValueError('The checkout does not match the expected tested SHA.')
    # Read the commit object: a shallow checkout's pretty-format parent list can be empty.
    headers = git('cat-file', '-p', 'HEAD').split('\n\n', 1)[0]
    parents = [line.split(' ', 1)[1] for line in headers.splitlines() if line.startswith('parent ')]
    if submitted != tested and (len(parents) < 2 or submitted not in parents):
        raise ValueError('The submitted SHA is neither the checkout nor a parent of the tested merge.')
    dirty = git('status', '--porcelain', '--untracked-files=no')
    if dirty:
        raise ValueError('Tracked source files changed after checkout; the commit cannot identify this capture.')
    return {'submitted_sha': submitted, 'tested_sha': tested, 'tested_tree_sha': tree,
        'event_sha': expected, 'parents': parents, 'tracked_source_clean': True,
        'repository': environment.get('GITHUB_REPOSITORY'), 'event': environment.get('GITHUB_EVENT_NAME'),
        'run_id': environment.get('GITHUB_RUN_ID'), 'run_attempt': environment.get('GITHUB_RUN_ATTEMPT')}


def check_draft_focus(page, base):
    """Cover P07-F01 and F02 with the sticky section tabs and a real image preview."""
    from playwright.sync_api import expect
    from smoke_workspace_assistant_browser import PNG

    original = page.viewport_size
    page.set_viewport_size({'width': 390, 'height': 844})
    try:
        page.goto(base + 'overview', wait_until='networkidle')
        draft = page.get_by_role('textbox', name='Ask the Assistant')
        page.get_by_role('button', name='Prepare a brief', exact=True).press('Enter')
        expect(draft).to_have_value('Help me prepare a brief for ')
        text = 'Prepare the rollout\nReview the project notes.'
        draft.fill(text)
        page.get_by_role('button', name='Plan a project', exact=True).press('Enter')
        expect(draft).to_be_focused()
        expect(draft).to_have_value(text)
        notice = page.locator('#ux-overview-draft-help')
        expect(notice).to_have_attribute('role', 'status')
        expect(notice).to_contain_text('Your draft is unchanged')
        expect(notice).to_contain_text('Plan a project')
        draft.fill(text + ' More context.')
        expect(notice).not_to_contain_text('unchanged')
        draft.fill(text)
        page.locator('.overview-context > summary').press('Enter')
        page.get_by_label('Project context', exact=True).select_option(PROJECT)
        page.locator('input[type=file]').set_input_files({
            'name': 'launch-fixture.png', 'mimeType': 'image/png', 'buffer': PNG})
        page.get_by_role('button', name='Continue in Assistant', exact=True).press('Enter')
        field = page.get_by_role('textbox', name='Message the Assistant')
        expect(field).to_have_value(text)
        expect(page.get_by_label('Project context', exact=True)).to_have_value(PROJECT)
        expect(page.get_by_role('list', name='Draft attachments')).to_contain_text('launch-fixture.png')
        page.evaluate('document.fonts.ready')
        page.get_by_role('button', name='Review agents', exact=True).press('Enter')
        expect(field).to_be_focused()
        updated = text + '\n\nWhich agents are available, and what work can they handle?'
        expect(field).to_have_value(updated)
        bounds = field.evaluate("""el => {
            const r = el.getBoundingClientRect(), style = getComputedStyle(el);
            const ring = parseFloat(style.outlineOffset) + parseFloat(style.outlineWidth);
            const nav = document.querySelector('.app-section-nav').getBoundingClientRect();
            const hits = [.1,.5,.9].flatMap(x => [.1,.5,.9].map(y =>
                el.contains(document.elementFromPoint(r.left+r.width*x, r.top+r.height*y))));
            return {top: r.top-ring, bottom: r.bottom+ring, nav: nav.bottom,
                    height: innerHeight, visible: hits.every(Boolean)};
        }""")
        assert bounds['visible'] and bounds['top'] >= bounds['nav'] and bounds['bottom'] <= bounds['height'], bounds
        page.go_back(wait_until='networkidle')
        expect(draft).to_have_value(updated)
        expect(page.locator('.overview-context-selection')).to_contain_text('1 attachment')
        expect(page.locator('.overview-context-selection')).to_contain_text('Preview service release')
    finally:
        page.set_viewport_size(original)


def assert_mobile_prompt_layout(page, width):
    """Keep the Home request field full-width and separate from its submit action on narrow screens."""
    if width > 360:
        return
    geometry = page.locator('.overview-prompt').evaluate("""root => {
        const field = root.querySelector('textarea');
        const button = root.querySelector('button[type="submit"]');
        const fieldBox = field.getBoundingClientRect();
        const buttonBox = button.getBoundingClientRect();
        return {
            field_bottom: fieldBox.bottom,
            button_top: buttonBox.top,
            field_width: fieldBox.width,
            field_height: fieldBox.height,
            field_min_height: getComputedStyle(field).minHeight,
            inline_min_height: field.style.minHeight,
            root_width: root.getBoundingClientRect().width
        };
    }""")
    if geometry['button_top'] < geometry['field_bottom'] - 1:
        raise AssertionError(('Home request field overlaps its submit button', width, geometry))
    if geometry['field_height'] < 60 or geometry['field_min_height'] != '62px' or geometry['inline_min_height'] != '62px':
        raise AssertionError(('Home request placeholder is clipped on a narrow screen', width, geometry))
    if geometry['field_width'] < geometry['root_width'] - 24:
        raise AssertionError(('Home request field is not full-width on a narrow screen', width, geometry))


class CaptureReport:
    """Persist completed evidence even when setup, a browser assertion or CI fails."""
    def __init__(self, output, base_url):
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.active = None
        self.value = {'status': 'NOT_RUN', 'evidence_kind': 'synthetic browser fixture',
            'fixture_id': FIXTURE_ID, 'workspace_id': WORKSPACE,
            'role': 'synthetic local operator; edit/review enabled; manage disabled; no mutation operations',
            'interception': 'Exact loopback origin; configured GET API fixtures; external requests and writes rejected',
            'base_url': base_url, 'source': None, 'runtime': {'python': platform.python_version(), 'os': platform.platform()},
            'checks': [{'id': f'{width}x{height}/{appearance}/{check}', 'status': 'NOT_RUN'}
                for width, height in VIEWPORTS for appearance in APPEARANCES for check in CHECKS],
            'screenshots': [], 'not_run': NOT_RUN.copy(), 'not_run_reason': 'Browser capture has not started.'}
        self.write()

    def write(self):
        counts = {state: sum(item['status'] == state for item in self.value['checks'])
            for state in ('PASS', 'FAIL', 'NOT_RUN', 'RUNNING')}
        self.value.update(passed=counts['PASS'], failed=counts['FAIL'],
            executed=counts['PASS'] + counts['FAIL'], skipped=counts['NOT_RUN'], running=counts['RUNNING'])
        temporary = self.output / 'report.json.tmp'
        temporary.write_text(json.dumps(self.value, indent=2) + '\n', encoding='utf-8')
        temporary.replace(self.output / 'report.json')

    def begin(self, width, height, appearance, check):
        identifier = f'{width}x{height}/{appearance}/{check}'
        self.active = next(item for item in self.value['checks'] if item['id'] == identifier)
        if self.active['status'] != 'NOT_RUN':
            raise ValueError('A capture check cannot be silently repeated.')
        self.active['status'] = 'RUNNING'
        self.write()

    def passed(self):
        if self.active is None or self.active['status'] != 'RUNNING':
            raise ValueError('No running check to complete.')
        self.active['status'] = 'PASS'
        self.active = None
        self.write()

    def fail(self, cause):
        if self.active is not None:
            self.active.update(status='FAIL', error=str(cause))
        self.value['status'] = 'FAIL' if self.value['status'] == 'RUNNING' else 'NOT_RUN'
        self.value['error'] = {'type': type(cause).__name__, 'message': str(cause)}
        if self.active is None and self.value['status'] == 'FAIL':
            self.value['infrastructure_error'] = True
        self.write()

    def complete(self):
        if any(item['status'] != 'PASS' for item in self.value['checks']) or self.value.get('error'):
            raise ValueError('An incomplete or failed capture cannot be marked PASS.')
        self.value['status'] = 'PASS'
        self.value.pop('not_run_reason', None)
        self.write()

    def screenshot(self, page, width, height, appearance, state):
        filename = f'{state}-{appearance}-{width}x{height}.png'
        page.screenshot(path=str(self.output / filename), full_page=False, animations='disabled')
        self.value['screenshots'].append({'file': filename, 'route': urlparse(page.url).path,
            'viewport': {'width': width, 'height': height}, 'appearance': appearance, 'state': state,
            'sha256': hashlib.sha256((self.output / filename).read_bytes()).hexdigest()})
        self.write()


def recovery_records():
    records = records_for(WORKSPACE)
    mission = records['missions'][0]
    mission.update(objective='Prepare the release brief', state='approved', plan_sha256=PLAN)
    mission['proposal'].update(summary='A concise release brief grounded in the recorded preview checks.',
        steps=['Review the preview checks.', 'Prepare the release brief.'],
        acceptance_criteria=['Claims match the recorded checks.'], open_questions=[])
    second = {**mission, 'id': SECOND_MISSION, 'objective': 'Prepare the workshop invitation',
        'proposal': {**mission['proposal'], 'summary': 'An invitation with the confirmed agenda and open questions.'}}
    records['missions'].append(second)
    project = records['projects']['items'][0]
    project.update(name='Preview service release', description='Turn the recorded checks into a clear team brief.')
    second_project = {**project, 'id': SECOND_PROJECT, 'name': 'Community workshop',
        'description': 'Give attendees the details they need.'}
    records['projects']['items'].append(second_project)
    records['overview/resources']['work_projects'] = [
        {**project, 'mission_ids': [MISSION], 'task_ids': [TASK]},
        {**second_project, 'mission_ids': [SECOND_MISSION], 'task_ids': [SECOND_TASK]},
    ]
    agents = records['organization/agents']
    agents[0].update(name='Coordinator', role='Planning and coordination', capabilities=['research'])
    agents[1].update(name='Researcher', role='Source review', capabilities=['research'])
    task = records[f'missions/{MISSION}/tasks'][0]
    task.update(title='Review the source notes', expected_result='A source summary with the remaining gaps.',
        version=3, work_reports=[{'id': REPORT, 'kind': 'local_validation',
            'summary': 'The recorded preview checks include the Home route and the work queue.\n\nIndependent QA is still pending.',
            'created_at': '2026-01-01T13:00:00Z', 'task_version': 2, 'artifact_sha256': 'c' * 64, 'artifact': None}])
    other_task = {**task, 'id': SECOND_TASK, 'mission_id': SECOND_MISSION, 'title': 'Review the workshop invitation',
        'evidence_ref_id': 'workshop-advice', 'work_reports': []}
    records[f'missions/{SECOND_MISSION}/tasks'] = [other_task]
    collaboration = records['organization/collaborations'][0]
    collaboration.update(response='## Preview release · source review\n\n**Recorded scope.** The source notes describe the Home and work-queue checks.\n\n**Open item.** Confirm the remaining evidence before publication.',
        purpose='Review the preview notes', expected_result='A source summary')
    records['organization/collaborations'].append({**collaboration, 'id': 'workshop-advice',
        'mission_id': SECOND_MISSION, 'response': '## Workshop invitation\n\nThe agenda is recorded. Confirm the venue before sharing.'})
    inbox = records['work-inbox']['items'][0]
    inbox.update(title=task['title'], expected_result=task['expected_result'], projects=[{'id': PROJECT, 'name': project['name']}])
    records['work-inbox']['items'].extend([
        {**inbox, 'id': SECOND_TASK, 'mission_id': SECOND_MISSION, 'title': other_task['title'],
            'projects': [{'id': SECOND_PROJECT, 'name': second_project['name']}]},
        {**inbox, 'id': MANUAL_TASK, 'kind': 'standalone', 'mission_id': None, 'title': 'Write the preview release notes',
            'state': 'pending', 'owner_agent_id': None, 'owner_type': 'human', 'owner_is_current_user': True},
    ])
    records['reviews'].update(items=[{'kind': 'task', 'mission_id': value['mission_id'], 'task_id': value['id'],
        'title': value['title'], 'state': 'review_ready', 'task_version': 3, 'evidence_sha256': 'b' * 64}
        for value in (task, other_task)], total=2)
    records['conversations'] = {'items': [], 'next_cursor': None}
    records[f'missions/{MISSION}/execution'] = None
    # An approved advisory Mission still checks code options. The API returns
    # JSON null when this exact scoped Mission has no patch proposal.
    records[f'missions/{MISSION}/patch-draft'] = None
    records[f'missions/{MISSION}/documents'] = {'items': [], 'next_cursor': None, 'partial': False}
    records[f'missions/{SECOND_MISSION}/execution'] = None
    records[f'missions/{SECOND_MISSION}/contracts'] = {'items': []}
    records[f'missions/{SECOND_MISSION}/plan/revisions'] = {'items': []}
    return records


def run(args):
    report = CaptureReport(args.output, args.base_url)
    page = None
    width, height, appearance = 0, 0, 'not-started'
    unexpected, failures = [], []
    try:
        report.value['source'] = source_provenance()
        report.value['fixture_sha256'] = hashlib.sha256(json.dumps(recovery_records(), sort_keys=True).encode()).hexdigest()
        report.value['runtime']['node'] = subprocess.check_output(['node', '--version'], text=True, timeout=10).strip()
        report.write()
        if args.initialize_only:
            return report.value
        # Initial provenance does not require the browser package to be installed.
        from playwright.sync_api import expect, sync_playwright

        report.value['runtime']['playwright'] = importlib.metadata.version('playwright')
        with sync_playwright() as p:
            options = {'headless': True}
            if args.chrome:
                options['executable_path'] = args.chrome
            browser = p.chromium.launch(**options)
            try:
                report.value['status'] = 'RUNNING'
                report.value.pop('not_run_reason', None)
                report.value['runtime']['browser'] = browser.version
                report.value['runtime']['browser_executable'] = args.chrome or p.chromium.executable_path
                report.write()
                for width, height in VIEWPORTS:
                    for appearance in APPEARANCES:
                        report.begin(width, height, appearance, 'component-sheet')
                        context = browser.new_context(viewport={'width': width, 'height': height},
                            color_scheme=appearance, service_workers='block')
                        page = context.new_page()
                        page.set_default_timeout(10000)
                        records, failures, requests, http_errors = recovery_records(), [], [], {}
                        records['projects']['items'].append({'id': 'foreign-project', 'workspace_id': 'another-workspace', 'name': 'Secret project from another workspace', 'status': 'active'})
                        unexpected = install(page, WORKSPACE, records=records, http_errors=http_errors,
                            workspace_name='Sample studio', operating_model='team')
                        # Popups and worker traffic without the main page's fixture routes stay blocked.
                        context.route('**/*', lambda route: reject_route(route, unexpected,
                            'Request does not belong to the configured fixture page.'))
                        page.on('pageerror', lambda error: failures.append(str(error)))
                        page.on('request', lambda request: requests.append(request.url) if '/api/' in request.url else None)
                        # Registered last so every request is checked before the API responder.
                        page.route('**/*', lambda route: guard_route(route, args.base_url, records, unexpected))

                        def reject_socket(socket):
                            unexpected.append({'method': 'WEBSOCKET', 'url': socket.url})
                            socket.close(code=1008, reason='WebSockets are outside this read-only fixture.')

                        context.route_web_socket('**/*', reject_socket)

                        def capture(state):
                            page.evaluate('async () => { await document.fonts.ready; window.scrollTo(0, 0); }')
                            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), (
                                width, height, appearance, state, 'page overflow')
                            assert not unexpected and not failures, (state, unexpected, failures)
                            report.screenshot(page, width, height, appearance, state)

                        try:
                            page.goto(args.base_url + '/__design/components', wait_until='networkidle')
                            expect(page.get_by_role('heading', name='Visual language and states')).to_be_visible()
                            swatches = page.locator('.ux-sheet-swatches')
                            for token in ('--ux-page', '--ux-text', '--ux-focus', '--ux-lead-action',
                                          '--ux-nav-selection', '--ux-success', '--ux-warning',
                                          '--ux-danger', '--ux-info'):
                                expect(swatches.get_by_text(token, exact=True)).to_be_visible()
                            expect(page.get_by_text('\u0645\u0631\u0627\u062c\u0639\u0629 \u0627\u0644\u0646\u062a\u064a\u062c\u0629', exact=True)).to_be_visible()
                            if width >= 1366:
                                page.evaluate("document.documentElement.style.zoom = '2'")
                                assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
                                page.evaluate("document.documentElement.style.zoom = '1'")
                            capture('component-sheet')
                            report.passed()
                            page.goto(args.base_url + f'/workspaces/{WORKSPACE}/overview', wait_until='networkidle')

                            report.begin(width, height, appearance, 'navigation')
                            overview_url = args.base_url + f'/workspaces/{WORKSPACE}/overview'
                            if width >= 960:
                                area_nav = page.get_by_role('navigation', name='Workspace areas')
                                expect(area_nav.get_by_role('link')).to_have_count(7)
                                for area in ('Home', 'Assistant', 'Work', 'Inbox', 'Team', 'Knowledge', 'Settings'):
                                    expect(area_nav.get_by_role('link', name=area, exact=True)).to_be_visible()
                                capture('navigation')
                                page.goto(args.base_url + f'/workspaces/{WORKSPACE}/knowledge', wait_until='networkidle')
                                expect(page.get_by_role('heading', name='Knowledge')).to_be_visible()
                                page.go_back()
                                expect(page).to_have_url(overview_url)
                            else:
                                page.get_by_role('button', name='Open workspace navigation').click()
                                drawer = page.get_by_role('dialog', name='Workspace sections')
                                expect(drawer).to_be_visible()
                                primary = drawer.locator('.workspace-mobile-links a')
                                expect(primary).to_have_count(7)
                                for area in ('Home', 'Assistant', 'Work', 'Inbox', 'Team', 'Knowledge', 'Settings'):
                                    expect(drawer.get_by_role('link', name=area, exact=True)).to_be_visible()
                                related = drawer.locator('.workspace-mobile-related')
                                for section in ('Projects', 'Missions', 'Goals'):
                                    expect(related.get_by_role('link', name=section, exact=True)).to_be_visible()
                                capture('navigation')
                                drawer.get_by_role('link', name='Team', exact=True).click()
                                expect(drawer).to_be_hidden()
                                expect(page).to_have_url(args.base_url + f'/workspaces/{WORKSPACE}/team')
                                expect(page.get_by_role('heading', name='Team')).to_be_visible()
                            page.goto(overview_url, wait_until='networkidle')
                            report.passed()

                            report.begin(width, height, appearance, 'home')
                            base = args.base_url.rstrip('/') + f'/workspaces/{WORKSPACE}/'
                            page.goto(base + 'overview', wait_until='networkidle')
                            expect(page.get_by_role('heading', name='Let’s move work forward.')).to_be_visible()
                            expect(page.locator('.overview-project-card')).to_have_count(2)
                            expect(page.locator('.overview-focus')).to_contain_text('2 decisions')
                            assert_mobile_prompt_layout(page, width)
                            assert page.locator('.overview-context').get_attribute('open') is None
                            capture('home')
                            report.passed()

                            report.begin(width, height, appearance, 'home-partial-failure')
                            http_errors['reviews'] = 500
                            page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                            expect(page.get_by_text('Your review queue could not be confirmed. You can still explore the work below.')).to_be_visible()
                            expect(page.locator('.overview-focus')).to_be_visible()
                            expect(page.locator('.overview-focus')).to_contain_text('Write the preview release notes')
                            expect(page.get_by_text('0 decisions', exact=False)).to_have_count(0)
                            capture('home-partial-failure')
                            report.passed()
                            http_errors.pop('reviews', None)
                            page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                            expect(page.get_by_text('Your review queue could not be confirmed. You can still explore the work below.')).to_have_count(0)

                            report.begin(width, height, appearance, 'home-empty')
                            saved_missions = records['missions']
                            saved_reviews = records['reviews']
                            saved_work_inbox = records['work-inbox']
                            saved_resources = records['overview/resources']
                            saved_agents = records['organization/agents']
                            records['missions'] = []
                            records['reviews'] = {'items': [], 'total': 0, 'offset': 0, 'truncated': False, 'release_ready': False}
                            records['work-inbox'] = {'items': [], 'next_cursor': None}
                            records['overview/resources'] = {**saved_resources, 'work_projects': []}
                            records['organization/agents'] = []
                            page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                            expect(page.locator('.overview-empty-card')).to_be_visible()
                            expect(page.get_by_text('Your next outcome starts here')).to_be_visible()
                            expect(page.get_by_role('link', name='Create a task')).to_have_attribute(
                                'href', f'/workspaces/{WORKSPACE}/tasks/new')
                            capture('home-empty')
                            report.passed()
                            records['missions'] = saved_missions
                            records['reviews'] = saved_reviews
                            records['work-inbox'] = saved_work_inbox
                            records['overview/resources'] = saved_resources
                            records['organization/agents'] = saved_agents
                            page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")

                            report.begin(width, height, appearance, 'command-menu')
                            command_trigger = page.get_by_role('button', name=(
                                'Find a page or action' if width >= 960 else 'Open workspace navigation'))
                            command_trigger.focus()
                            page.keyboard.press('Control+k')
                            command_dialog = page.get_by_role('dialog', name='Find a page or action')
                            expect(command_dialog).to_be_visible()
                            command_search = command_dialog.get_by_role('combobox', name='Find a page or action')
                            command_results = command_dialog.get_by_role('option')
                            command_search.fill('Create a task')
                            expect(command_results).to_contain_text('Create a task')
                            command_search.fill('Secret project from another workspace')
                            expect(command_results).to_have_count(0)
                            command_search.fill('Projects')
                            expect(command_results).to_contain_text('Projects')
                            capture('command-menu')
                            page.keyboard.press('ArrowDown')
                            page.keyboard.press('Enter')
                            expect(page.get_by_role('heading', name='Projects')).to_be_visible()
                            expect(command_dialog).to_be_hidden()
                            expect(command_trigger).to_be_focused()
                            page.keyboard.press('Control+k')
                            expect(command_dialog).to_be_visible()
                            command_search.fill('Create a task')
                            expect(command_results).to_contain_text('Create a task')
                            previous_url = page.url
                            records['capabilities'] = {'mode': 'local', 'role': 'viewer', 'edit': False,
                                'review': False, 'manage': False, 'operations': []}
                            # Revoke on the server while the old option is still visible.
                            records['_command_check'] = True
                            page.keyboard.press('Enter')
                            denial = command_dialog.get_by_role('alert')
                            expect(denial).to_be_visible()
                            records.pop('_command_check')
                            empty_results = command_dialog.get_by_role('status').filter(has_text='No matching pages or actions.')
                            expect(empty_results).to_be_visible()
                            expect(command_results).to_have_count(0)
                            expect(denial).to_have_text('This command is no longer available in this workspace.')
                            expect(denial).to_be_visible()
                            expect(command_search).to_be_focused()
                            expect(page).to_have_url(previous_url)
                            command_search.fill('Projects')
                            expect(denial).to_have_count(0)
                            expect(command_results).to_contain_text('Projects')
                            page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                            command_search.fill('Create a task')
                            expect(command_dialog.get_by_role('status')).to_contain_text('No matching pages or actions.')
                            command_search.fill('Settings')
                            expect(command_dialog.get_by_role('status')).to_contain_text('No matching pages or actions.')
                            command_search.fill('Review decisions')
                            expect(command_dialog.get_by_role('status')).to_contain_text('No matching pages or actions.')
                            page.keyboard.press('Escape')
                            expect(command_dialog).to_be_hidden()
                            expect(command_trigger).to_be_focused()
                            records['capabilities'] = {'mode': 'local', 'role': 'operator', 'edit': True,
                                'review': True, 'manage': False, 'operations': []}
                            page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                            report.passed()
                            page.goto(base + 'overview', wait_until='networkidle')

                            report.begin(width, height, appearance, 'handoff')
                            page.get_by_role('textbox', name='Ask the Assistant').fill('Prepare the release brief from the saved checks.')
                            page.locator('.overview-context > summary').click()
                            page.get_by_label('Project context', exact=True).select_option(PROJECT)
                            page.locator('input[type=file]').set_input_files({'name': 'preview-notes.txt',
                                'mimeType': 'text/plain', 'buffer': b'Synthetic preview checks.'})
                            page.get_by_role('button', name='Continue in Assistant', exact=True).click()
                            expect(page.get_by_role('textbox', name='Message the Assistant')).to_have_value('Prepare the release brief from the saved checks.')
                            expect(page.get_by_label('Project context', exact=True)).to_have_value(PROJECT)
                            expect(page.get_by_role('list', name='Draft attachments')).to_contain_text('preview-notes.txt')
                            page.go_back(wait_until='networkidle')
                            expect(page.get_by_role('textbox', name='Ask the Assistant')).to_have_value('Prepare the release brief from the saved checks.')
                            expect(page.locator('.overview-context-selection')).to_contain_text('Preview service release')
                            expect(page.locator('.overview-context-selection')).to_contain_text('1 attachment')
                            capture('home-return')
                            if width == 390:
                                check_draft_focus(page, base)
                            report.passed()

                            report.begin(width, height, appearance, 'work-filter')
                            page.goto(base + 'tasks', wait_until='networkidle')
                            expect(page.get_by_role('button', name='Filters', exact=False)).to_be_visible()
                            work_summary = page.locator('.work-inbox-overview').filter(
                                has=page.get_by_text('Summary for this view', exact=True))
                            mine_url = args.base_url.rstrip('/') + f'/api/workspaces/{WORKSPACE}/work-inbox?owner=mine&include_summary=true'
                            with page.expect_request(lambda request: request.method == 'GET' and request.url == mine_url):
                                page.get_by_role('button', name='My tasks', exact=True).click()
                            expect(page.locator('.work-inbox-row')).to_have_count(1)
                            expect(work_summary).to_contain_text('1 matching task in this view')
                            expect(work_summary).to_contain_text('No agent profiles are assigned in this view.')
                            expect(page.locator('.work-inbox')).to_contain_text('Write the preview release notes')
                            page.get_by_role('button', name='All tasks', exact=True).click()
                            expect(page.locator('.work-inbox-row')).to_have_count(3)
                            expect(work_summary).to_contain_text('3 matching tasks in this view')
                            expect(work_summary).to_contain_text('1 assigned agent profile · 0 queued · 0 dispatching · 0 unknown outcomes')
                            assert not unexpected and not failures, (unexpected, failures)
                            report.passed()
                            report.begin(width, height, appearance, 'work-empty-search')
                            search = page.locator('.work-inbox-filters input[type=search]')
                            toggle = page.locator('.work-inbox-filter-toggle')
                            expect(page.locator('.work-inbox input[type=search]:visible')).to_have_count(1)
                            workspace_toggle = page.locator('.work-search-toggle')
                            workspace_query = page.locator('.work-space-search input')
                            workspace_toggle.press('Enter')
                            expect(workspace_query).to_be_focused()
                            workspace_query.fill('unsubmitted workspace query')
                            workspace_query.press('Escape')
                            expect(workspace_toggle).to_be_focused()
                            expect(workspace_query).to_be_hidden()
                            expect(search).to_have_value('')
                            workspace_toggle.press('Enter')
                            expect(workspace_query).to_have_value('unsubmitted workspace query')
                            workspace_toggle.click()
                            expect(workspace_query).to_be_hidden()
                            search.fill('no-such-task')
                            toggle.press('Enter')
                            tag = page.locator('.work-inbox-filter-fields input')
                            tag.fill('draft-only')
                            tag.press('Escape')
                            expect(toggle).to_be_focused()
                            expect(toggle).to_have_attribute('aria-expanded', 'false')
                            expect(tag).to_have_value('')
                            expect(search).to_have_value('no-such-task')
                            search.press('Enter')
                            expect(page.get_by_role('heading', name='No matching tasks', exact=True)).to_be_visible()
                            expect(search).to_have_value('no-such-task')
                            expect(work_summary).to_contain_text('0 matching tasks in this view')
                            capture('work-empty-search')
                            page.locator('.work-inbox-empty-clear').press('Enter')
                            expect(page.get_by_role('button', name='All tasks', exact=True)).to_be_focused()
                            expect(search).to_have_value('')
                            expect(page.locator('.work-inbox-row')).to_have_count(3)
                            report.passed()

                            report.begin(width, height, appearance, 'work-pagination')
                            search.fill('notes')
                            search.press('Enter')
                            more = page.locator('.work-inbox-pagination button')
                            expect(more).to_be_enabled()
                            expect(page.locator('.work-inbox-row')).to_have_count(1)
                            expect(work_summary).to_contain_text('2 matching tasks in this view')
                            page.get_by_role('button', name='Board', exact=True).press('Enter')
                            expect(page.locator('.work-board')).to_contain_text('Review the source notes')
                            records['_fail_next_page'] = True
                            more.press('Enter')
                            retry_page = page.get_by_role('button', name='Retry next page')
                            expect(retry_page).to_be_visible()
                            expect(search).to_have_value('notes')
                            expect(page.locator('.work-board .work-inbox-row')).to_have_count(1)
                            expect(work_summary).to_contain_text('2 matching tasks in this view')
                            capture('work-page-error')
                            retry_page.press('Enter')
                            expect(page.locator('.work-board .work-inbox-row')).to_have_count(2)
                            expect(more).to_have_count(0)
                            expect(work_summary).to_contain_text('2 matching tasks in this view')
                            expect(search).to_have_value('notes')
                            capture('work-pagination')
                            page.get_by_role('button', name='List', exact=True).press('Enter')
                            expect(page.locator('.work-inbox-table .work-inbox-row')).to_contain_text(
                                ['Review the source notes', 'Write the preview release notes'])
                            page.locator('.work-inbox-clear').press('Enter')
                            expect(page.locator('.work-inbox-row')).to_have_count(3)
                            report.passed()

                            report.begin(width, height, appearance, 'work')
                            expect(work_summary).to_be_visible()
                            capture('work')
                            report.passed()

                            report.begin(width, height, appearance, 'work-board')
                            page.get_by_role('button', name='Board', exact=True).click()
                            expect(page.get_by_role('region', name='Task board')).to_be_visible()
                            expect(page.locator('.work-board-column')).to_have_count(5)
                            expect(page.locator('.work-board')).to_contain_text('Recorded outcomes')
                            capture('work-board')
                            visible_tasks = page.locator('.work-board .work-inbox-row')
                            before_jump = visible_tasks.evaluate_all("rows => rows.map(row => row.dataset.taskId)")
                            jump = page.get_by_role('combobox', name='Jump to column')
                            jump.select_option('outcomes')
                            expect(page.locator('.work-board-column[data-column=outcomes] h3')).to_be_focused()
                            assert before_jump == visible_tasks.evaluate_all("rows => rows.map(row => row.dataset.taskId)")
                            report.passed()

                            report.begin(width, height, appearance, 'work-recovery')
                            http_errors['projects'] = 503
                            manual = records['work-inbox']['items'][-1]
                            original = manual['state']
                            manual['state'] = 'future_state'
                            page.reload(wait_until='networkidle')
                            expect(page.locator('.work-inbox-row')).to_have_count(3)
                            expect(page.locator('.work-inbox-state[data-state=future_state]')).to_contain_text('Status needs inspection')
                            toggle.press('Enter')
                            retry_projects = page.get_by_role('button', name='Retry projects')
                            expect(retry_projects).to_be_visible()
                            capture('work-project-failure')
                            http_errors.pop('projects')
                            retry_projects.press('Enter')
                            expect(retry_projects).to_have_count(0)
                            expect(page.locator('.work-inbox-filter-fields')).to_contain_text('Preview service release')
                            toggle.press('Enter')
                            manual['state'] = original
                            previous = records['capabilities']
                            records['capabilities'] = dict(previous, role='viewer', edit=False, review=False)
                            page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                            expect(page.locator('.work-inbox-new')).to_have_count(0)
                            expect(page.locator('.work-inbox-row')).to_have_count(3)
                            capture('work-viewer')
                            records['capabilities'] = previous
                            page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                            expect(page.locator('.work-inbox-new')).to_be_visible()
                            records['_archived'] = True
                            page.reload(wait_until='networkidle')
                            expect(page.locator('.work-inbox-row')).to_have_count(3)
                            expect(page.locator('.work-inbox-new')).to_have_count(0)
                            capture('work-archived')
                            records.pop('_archived')
                            report.passed()

                            report.begin(width, height, appearance, 'mission-results')
                            page.goto(base + f'missions/{MISSION}', wait_until='networkidle')
                            expect(page.get_by_role('heading', name='Results from this mission')).to_be_visible()
                            expect(page.locator('.mission-result-preview')).to_contain_text('Preview release · source review')
                            expect(page.locator('.mission-result-preview')).to_contain_text('Task version 3')
                            expect(page.locator('.mission-result-preview')).to_contain_text('Advice needs review')
                            advice_link = page.get_by_role('link', name='Inspect task advice')
                            assert 'revision=3' in advice_link.get_attribute('href')
                            page.get_by_role('button', name='Local validation report', exact=False).click()
                            expect(page.locator('.mission-result-preview')).to_contain_text('Report recorded')
                            expect(page.locator('.mission-result-preview')).to_contain_text('Reported at task version 2')
                            expect(page.get_by_role('link', name='Download report')).to_have_count(0)
                            page.get_by_role('button', name='Recorded advice', exact=False).click()
                            expect(page.locator('.mission-result-preview')).to_contain_text('Preview release · source review')
                            assert not unexpected and not failures, (unexpected, failures)
                            report.passed()
                            report.begin(width, height, appearance, 'mission')
                            capture('mission')
                            report.passed()

                            report.begin(width, height, appearance, 'access-failure')
                            http_errors['capabilities'] = 403
                            page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                            expect(page.locator('.mission-result-preview')).to_have_count(0)
                            expect(page.get_by_role('button', name='Retry access', exact=True)).to_be_visible()
                            capture('mission-access-unavailable')
                        except Exception:
                            # Preserve the failing page before closing its isolated context.
                            try:
                                report.screenshot(page, width, height, appearance, 'failure')
                            except Exception as diagnostic:
                                report.value['diagnostic_capture_error'] = str(diagnostic)
                            raise
                        finally:
                            context.close()
                            page = None
                            assert not unexpected and not failures, ('after context close', unexpected, failures)
                        report.value.setdefault('observed_api_reads', []).append({'viewport': f'{width}x{height}',
                            'appearance': appearance, 'urls': sorted(set(requests))})
                        report.passed()
            finally:
                browser.close()
        report.complete()
        return report.value
    except Exception as cause:
        report.value['unexpected_requests'] = unexpected
        report.value['page_errors'] = failures
        report.fail(cause)
        raise
    finally:
        print(json.dumps({key: report.value[key] for key in ('status', 'executed', 'passed', 'failed', 'skipped')}))
        print(str(report.output / 'report.json'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:5173')
    parser.add_argument('--chrome', help='Optional installed executable; otherwise use Playwright Chromium.')
    parser.add_argument('--output', required=True)
    parser.add_argument('--initialize-only', action='store_true', help='Record source and NOT_RUN evidence before installing dependencies.')
    args = parser.parse_args()
    try:
        preview_origin(args.base_url)
    except ValueError as error:
        parser.error(str(error))
    run(args)
