"""Join one granted HTTPS observation to a signed, networkless Workbench rendering.

The caller supplies neither a URL nor HTML. Both grants must still be valid.
No second GET, script evaluation, session or arbitrary element interaction.
"""
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from uuid import UUID

from fastapi import HTTPException, Query, Request, Response
from sqlalchemy import select

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.conversations import principal
from agentic_company.tool_invocation import _read_receipt_is_current
from agentic_company.tool_models import ToolGrantRow, ToolInvocationRow
from agentic_company.tool_registry import APPROVED_HTTP_READ, approved_https_urls
from agentic_company.workbench_contract import SHA_PATTERN, sha


class _Structure(HTMLParser):
    """Bounded source landmarks only. Do not copy page content into review links."""
    def __init__(self):
        super().__init__()
        self.tags = []
        self.suppressed = []

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style', 'template', 'noscript', 'iframe', 'object', 'svg', 'title'}:
            self.suppressed.append(tag)
        if not self.suppressed and tag in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'table', 'figure'}:
            if len(self.tags) < 64:
                self.tags.append(tag)

    def handle_endtag(self, tag):
        if self.suppressed and self.suppressed[-1] == tag:
            self.suppressed.pop()


def observation(session, row, source):
    reads = session.scalars(select(ToolInvocationRow).where(
        ToolInvocationRow.workspace_id == row.workspace_id, ToolInvocationRow.run_id == row.run_id,
        ToolInvocationRow.tool_key == APPROVED_HTTP_READ.key,
    ).order_by(ToolInvocationRow.created_at.desc()).limit(2)).all()
    if not reads or (len(reads) == 2 and reads[0].created_at == reads[1].created_at):
        raise HTTPException(409, "BROWSER_OBSERVATION_UNAVAILABLE")
    read = reads[0]
    grant = session.get(ToolGrantRow, read.grant_id)
    runner = session.get(ToolGrantRow, row.grant_id)
    if not grant or not runner or grant.agent_id != runner.agent_id:
        raise HTTPException(409, "BROWSER_OBSERVATION_UNAVAILABLE")
    try:
        expiry = grant.expires_at
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry <= datetime.now(timezone.utc) or not _read_receipt_is_current(
                session, row.workspace_id, grant.id, read, None):
            raise ValueError()
        data = json.loads(read.result_json)
        captured = datetime.fromisoformat(data['captured_at'])
        if (captured.tzinfo is None or captured > datetime.now(timezone.utc)
                or data['media_type'] != 'text/html' or len(source) > 65536
                or data['body_sha256'] != sha(source)
                or data['source_url'] not in approved_https_urls('AGENTIC_COMPANY_APPROVED_BROWSER_URLS')):
            raise ValueError()
    except (ValueError, KeyError, TypeError, RecursionError):
        raise HTTPException(409, "BROWSER_OBSERVATION_UNAVAILABLE") from None
    return {'invocation_id': read.id, 'read_sha256': read.result_sha256,
            'observed_at': data['captured_at'], 'target': data['source_url'],
            'redirect_chain': [], 'profile': 'http.read-v1/workbench-browser-v1'}


def register_browser_snapshot(app, factory, job_path, current, verified_result):
    @app.get(job_path + '/browser-snapshot')
    def snapshot(workspace_id: str, job_id: UUID, request: Request, response: Response,
                 expected_generation: str | None = Query(None, pattern=SHA_PATTERN),
                 element_ref: str | None = Query(None, pattern=SHA_PATTERN), download: bool = False):
        response.headers['Cache-Control'] = 'no-store'
        with factory() as session:
            row, manifest, key, source = current(session, workspace_id, str(job_id), principal(request))
            if 'browser_observation' not in manifest:
                raise HTTPException(409, 'BROWSER_SCREENSHOT_REQUIRED')
            result = verified_result(session, row, manifest, key, source)
            if not result or json.loads(result.receipt_json)['status'] != 'completed':
                raise HTTPException(409, 'BROWSER_SCREENSHOT_REQUIRED')
            # Signature verification above validates the source, image, PNG and dimensions.
            current_read = observation(session, row, source)
            if sha(canonical_json(current_read)) != manifest['browser_observation']['sha256']:
                raise HTTPException(409, 'BROWSER_SNAPSHOT_STALE')
            pins = {**current_read, 'workspace_id': workspace_id, 'native_run_id': row.run_id,
                    'job_id': row.id, 'manifest_sha256': row.manifest_sha256,
                    'receipt_sha256': result.receipt_sha256, 'source_sha256': sha(source),
                    'image_id': manifest['sandbox_manifest']['image_id'], 'viewport': [1280, 900],
                    'screenshot_sha256': sha(result.artifact)}
            generation = sha(canonical_json(pins))
            if (expected_generation is not None or element_ref or download) and expected_generation != generation:
                raise HTTPException(409, 'BROWSER_SNAPSHOT_STALE')
            parser = _Structure()
            parser.feed(source.decode('utf-8-sig'))
            parser.close()
            landmarks = [{'tag': tag, 'ordinal': index,
                          'ref': sha(canonical_json([generation, index, tag]))}
                         for index, tag in enumerate(parser.tags)]
            if element_ref:
                landmarks = [item for item in landmarks if item['ref'] == element_ref]
                if not landmarks:
                    raise HTTPException(409, 'BROWSER_ELEMENT_STALE')
            if download:
                return Response(result.artifact, media_type='image/png', headers={
                    'Content-Disposition': 'attachment; filename="screenshot.png"',
                    'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
            return {**pins, 'generation': generation, 'source_landmarks': landmarks,
                    'functional_qa': False, 'untrusted_page': True,
                    'handoff': f'{request.url.path}?expected_generation={generation}'}
