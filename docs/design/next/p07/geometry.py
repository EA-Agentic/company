from playwright.sync_api import sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import install, sections, STAMP, MISSION, TASK
from pathlib import Path
import argparse
parser = argparse.ArgumentParser(description='Use PYTHONPATH=scripts and a loopback preview on port 4914')
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--chrome', required=True)
args = parser.parse_args()
out = args.output
out.mkdir(mode=448, parents=True, exist_ok=False)
base = 'http://127.0.0.1:4914'
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=args.chrome)
    for width in [1366, 390, 320, 1853]:
        for theme in ['dark', 'light']:
            p = b.new_page(viewport={'width': width, 'height': 900 if width != 1366 else 768}, color_scheme=theme, service_workers='block')
            failures = []
            p.on('pageerror', lambda e: failures.append(str(e)))
            p.set_default_timeout(4000)
            records = recovery_records()
            records.update({'routines': dict(items=[], next_before=None), 'version-control/branches': dict(items=[], initialized=False, partial=False), 'version-control/changes': dict(items=[], next_before=None), f'missions/{MISSION}/tasks/{TASK}/native-run': None})
            unexpected = install(p, WORKSPACE, records=records, workspace_name='Test')
            p.route('**/api/workspaces', lambda r: r.fulfill(json=[dict(id=WORKSPACE, name='Test', description='', blueprint_id='fixture-company', created_at=STAMP)]) if r.request.method == 'GET' else r.abort())
            for slug in ['directory'] + sections():
                p.goto(base + ('/' if slug == 'directory' else f'/workspaces/{WORKSPACE}/{slug}'), wait_until='networkidle')
                p.evaluate('document.fonts.ready')
                name = slug.split('/')[0]
                if slug == 'directory':
                    assert p.locator('.directory-identity small').bounding_box()['y'] >= p.locator('.directory-identity strong').bounding_box()['y'] + 12
                if slug == 'assistant':
                    print('COMPOSER', width, theme, p.locator('.assistant-welcome .assistant-composer').count())
                diff = p.evaluate('document.documentElement.scrollWidth-document.documentElement.clientWidth')
                if '/' not in slug:
                    p.screenshot(path=out / f'{name}-{theme}-{width}.png')
                print(width, theme, slug, 'overflow', diff, 'alerts', p.locator('[role=alert]').count(), 'errors', failures, 'unknown', unexpected, flush=True)
                assert diff == 0 and (not failures) and (not unexpected) and (p.locator('[role=alert]').count() == 0)
            p.close()
    b.close()
