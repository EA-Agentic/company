"""UX1-29 populated views at five widths and real Chromium 200% tab zoom."""

import argparse
import json
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from ux1_responsive_fixtures import MISSION, TASK, install, records_for, sections


SIZES = ((320, 720), (390, 844), (768, 1024), (1280, 800), (1440, 900))


def visit(page, base_url, workspace_id, label, set_zoom=None):
    records = records_for(workspace_id)
    records[f"missions/{MISSION}/documents"] = {"items": [], "next_cursor": None, "partial": False}
    records.update({f"missions/{MISSION}/tasks/{TASK}/native-run": None,
                    "routines": {"items": [], "next_before": None},
                    "version-control/branches": {"items": [], "initialized": False, "partial": False},
                    "version-control/changes": {"items": [], "next_before": None}})
    unexpected = install(page, workspace_id, records=records)
    errors, writes, failures = [], [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: writes.append(request.url)
            if request.method not in ('GET', 'HEAD', 'OPTIONS') else None)
    for section in sections():
        page.goto(f'{base_url.rstrip("/")}/workspaces/{workspace_id}/{section}', wait_until='networkidle')
        if set_zoom:
            assert set_zoom() == 2
            page.wait_for_function('devicePixelRatio === 2 && visualViewport.scale === 1')
        page.locator('.workspace-page-header h1, .workspace-header h1').wait_for()
        if section == 'conversations' and label.startswith('320x'):
            composer = page.get_by_role('textbox', name='Your message', exact=True)
            composer.fill('Mobile draft SKU-123')
            original = page.viewport_size
            page.set_viewport_size({'width': original['width'], 'height': 360})
            composer.scroll_into_view_if_needed()
            assert composer.evaluate('(node) => parseFloat(getComputedStyle(node).fontSize)') >= 16
            save = page.get_by_role('button', name='Save message', exact=True)
            save.scroll_into_view_if_needed()
            assert save.bounding_box()['y'] + save.bounding_box()['height'] <= page.evaluate('innerHeight') + 1
            page.set_viewport_size(original)
            assert composer.input_value() == 'Mobile draft SKU-123'
        if section == 'knowledge':
            page.locator('.knowledge-layout aside button').first.click()
            page.locator('.knowledge-source-text.safe-markdown h1').wait_for()
        if section == 'team':
            page.get_by_role('button', name='List', exact=True).first.click()
            page.locator('.ux-team-explorer-list button').first.click()
            if page.get_by_role('dialog', name='Selected profile', exact=True).is_visible():
                rect = page.get_by_role('dialog', name='Selected profile', exact=True).bounding_box()
                assert rect['width'] <= page.evaluate('innerWidth') + 1
                page.keyboard.press('Escape')
            else:
                page.get_by_role('button', name='Close details', exact=True).click()
        dimensions = page.evaluate('''() => ({width:innerWidth,document:document.documentElement.scrollWidth,
            bad:[...document.querySelectorAll('.content *')].filter(e=>{const r=e.getBoundingClientRect();
                return r.width>0&&r.right>innerWidth+2&&!e.closest('.ux-graph,.code-diff-scroll,pre');
            }).slice(0,5).map(e=>e.tagName+'.'+(typeof e.className==='string'?e.className:''))})''')
        if dimensions['document'] > dimensions['width'] + 1:
            failures.append((section, dimensions))
        assert not unexpected and not errors and not writes, (label, section, unexpected, errors, writes)
    assert not failures, (label, failures)
    return {'scenario': label, 'populated_views': len(sections()), 'writes': 0, 'pageerrors': 0, 'overflow': 0}


def run(args):
    results = []
    with sync_playwright() as p:
        if not args.zoom_only:
            browser = p.chromium.launch(headless=True, executable_path=args.chrome)
            try:
                for width, height in SIZES:
                    if args.width and width != args.width:
                        continue
                    page = browser.new_page(viewport={'width': width, 'height': height})
                    results.append(visit(page, args.base_url, args.workspace_id, f'{width}x{height}'))
                    page.close()
            finally:
                browser.close()
        if not args.skip_zoom:
            zoom_chrome = Path(args.zoom_chrome) if args.zoom_chrome else next(iter(sorted(
                Path.home().glob('.cache/ms-playwright/chromium-*/chrome-linux64/chrome'), reverse=True)), None)
            if zoom_chrome is None or not zoom_chrome.is_file():
                raise RuntimeError('Real tab zoom requires an installed Chromium testing binary; use --zoom-chrome. No zoom pass is inferred.')
            with tempfile.TemporaryDirectory(prefix='ux1-real-zoom-') as directory:
                root = Path(directory)
                extension = root / 'extension'
                extension.mkdir()
                (extension / 'manifest.json').write_text(json.dumps({'manifest_version': 3, 'name': 'UX1 isolated tab zoom',
                    'version': '1.0', 'permissions': ['tabs'], 'background': {'service_worker': 'worker.js'}}))
                (extension / 'worker.js').write_text('chrome.runtime.onInstalled.addListener(() => {});')
                context = p.chromium.launch_persistent_context(str(root / 'profile'), headless=True,
                    executable_path=str(zoom_chrome), no_viewport=True, args=['--window-size=1280,900',
                    '--disable-extensions-except=' + str(extension), '--load-extension=' + str(extension)])
                try:
                    worker = context.service_workers[0] if context.service_workers else context.wait_for_event('serviceworker', timeout=10000)
                    page = context.pages[0]
                    # Load only synthetic data, then use the browser's tab zoom API.
                    install(page, args.workspace_id)
                    page.goto(f'{args.base_url.rstrip("/")}/workspaces/{args.workspace_id}/overview', wait_until='networkidle')
                    # Tab-scoped zoom resets on navigation, so assert and set it for every view.
                    # https://developer.chrome.com/docs/extensions/reference/api/tabs#method-setZoom
                    def set_zoom():
                        return worker.evaluate('''async origin => {const tabs=await chrome.tabs.query({});
                            const tab=tabs.find(item=>item.url?.startsWith(origin));
                            await chrome.tabs.setZoomSettings(tab.id,{mode:'automatic',scope:'per-tab'});
                            await chrome.tabs.setZoom(tab.id,2);return chrome.tabs.getZoom(tab.id);}''', args.base_url.rstrip('/') + '/')
                    results.append(visit(page, args.base_url, args.workspace_id, 'real-tab-zoom-200', set_zoom))
                    metrics = page.evaluate('({css_width:innerWidth,outer_width:outerWidth,dpr:devicePixelRatio,visual_scale:visualViewport.scale})')
                    assert metrics['dpr'] == 2 and metrics['css_width'] * 2 <= metrics['outer_width'] + 2, metrics
                    results[-1].update({'browser_zoom': 2, **metrics})
                finally:
                    context.close()
    print(json.dumps(results))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:5175')
    parser.add_argument('--workspace-id', required=True)
    parser.add_argument('--chrome', default='/usr/bin/google-chrome')
    parser.add_argument('--zoom-chrome')
    parser.add_argument('--width', type=int, choices=[size[0] for size in SIZES])
    parser.add_argument('--skip-zoom', action='store_true')
    parser.add_argument('--zoom-only', action='store_true')
    run(parser.parse_args())
