"""Follow a signed browser job through the ordinary production React Run panel."""
from pathlib import Path
import hashlib
import json
import os
import pytest

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from acceptance_spa import serve
from test_m4_browser_snapshot import https_fixture, test_browser_snapshot_rechecks_native_read_and_signed_job as run_fixture
from test_model_connections import master_key


@pytest.mark.skipif(not os.getenv("M4_SNAPSHOT_CHROME") or not os.getenv("M4_SNAPSHOT_DIR"),
                    reason="Requires a built frontend, isolated Chromium and screenshot directory")
def test_handoff(tmp_path, monkeypatch, master_key, https_fixture):
    out = Path(os.environ["M4_SNAPSHOT_DIR"])
    original = TestClient.get
    journeys = []
    conversation = None

    def observe(client, url, **kwargs):
        nonlocal conversation
        response = original(client, url, **kwargs)
        if '/turns/' in url and url.endswith('/workbench-jobs'):
            conversation = url.removeprefix('/api').split('/turns/')[0]
        if response.status_code == 200 and url.endswith('/browser-snapshot') and not journeys:
            expected = response.json()
            with serve(client.app, Path('apps/web/dist').resolve()) as origin, sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.environ["M4_SNAPSHOT_CHROME"])
                for width, height in ((320, 740), (390, 844), (1366, 768)):
                    for theme in ('light', 'dark'):
                        context = browser.new_context(viewport={'width': width, 'height': height}, color_scheme=theme)
                        page = context.new_page()
                        errors = []
                        page.on('pageerror', lambda e: errors.append(str(e)))
                        page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
                        page.set_default_timeout(6000)
                        page.goto(origin + conversation, wait_until='networkidle')
                        page.locator('.run-inspection > summary').first.press('Enter')
                        page.get_by_text('Offline Workbench jobs', exact=True).press('Enter')
                        page.get_by_role('button', name='Load current jobs and eligible grants').press('Enter')
                        link = page.get_by_role('link', name='Inspect snapshot evidence (JSON)')
                        selector = page.get_by_role('combobox', name='Exact approved Workbench grant')
                        limits = selector.evaluate("el => [el.getBoundingClientRect().right, el.closest('details').getBoundingClientRect().right]")
                        assert limits[0] <= limits[1] + 1 and limits[0] <= width
                        page.get_by_role('button', name='Check snapshot identity').press('Enter')
                        download_link = page.get_by_role('link', name='Download verified screenshot')
                        download_link.wait_for()
                        assert download_link.get_attribute('href') == expected['handoff'] + '&download=true'
                        assert expected['source_sha256'] in page.get_by_role('region', name='Browser observation').inner_text()
                        link.focus()
                        assert link.get_attribute('href') == url
                        assert not page.evaluate('document.documentElement.scrollWidth > innerWidth')
                        file = f'handoff-{width}-{theme}.png'
                        page.screenshot(path=out / file)
                        with context.expect_event("response", predicate=lambda r: r.url == origin + url) as observed:
                            with context.expect_page() as opened:
                                link.press('Enter')
                        view = opened.value
                        view.wait_for_load_state('domcontentloaded')
                        assert view.url == origin + url
                        assert observed.value.status == 200
                        receipt = observed.value.json()
                        assert expected['generation'] in view.locator('body').inner_text()
                        for field in ('generation', 'invocation_id', 'source_sha256', 'screenshot_sha256',
                                      'observed_at', 'target', 'redirect_chain'):
                            assert receipt[field] == expected[field], field
                        assert receipt['functional_qa'] is False
                        assert receipt['untrusted_page'] is True
                        pinned = receipt['handoff']
                        assert pinned == expected['handoff'] and pinned.startswith(url + '?')
                        download = context.request.get(origin + pinned + '&download=true', max_redirects=0)
                        assert download.status == 200
                        artifact = download.body()
                        assert artifact.startswith(b'\x89PNG\r\n\x1a\n')
                        assert hashlib.sha256(artifact).hexdigest() == expected['screenshot_sha256']
                        # Keep the reviewed bytes distinct from the user-interface capture.
                        (out / ('download-' + file)).write_bytes(artifact)
                        assert not errors
                        journeys.append(dict(width=width, height=height, theme=theme, route=conversation,
                                             evidence=url, generation=expected['generation'], image=file,
                                             download='download-' + file, download_bytes=len(artifact),
                                             screenshot_sha256=expected['screenshot_sha256'],
                                             ui_capture_sha256=hashlib.sha256((out / file).read_bytes()).hexdigest()))
                        context.close()
                browser.close()
        return response

    monkeypatch.setattr(TestClient, 'get', observe)
    run_fixture(tmp_path, master_key, monkeypatch, https_fixture)
    assert len(journeys) == 6
    (out / 'handoff.json').write_text(json.dumps(journeys, indent=2) + '\n')
