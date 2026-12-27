"""Measure actual keyboard outlines against the opaque workspace navigation surface."""

import argparse
import json
from pathlib import Path
import re

from playwright.sync_api import sync_playwright

from smoke_ux1_accessibility_browser import activate, contrast
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import install, MISSION, TASK


def opaque(value):
    match = re.fullmatch(r'rgb\((\d+), (\d+), (\d+)\)', value)
    assert match, ('Expected opaque sRGB', value)
    return '#' + ''.join(f'{int(channel):02x}' for channel in match.groups())


def measure(page, theme, width):
    mobile = width < 768
    if mobile:
        activate(page, page.get_by_role('button', name='Open workspace navigation'))
    nav = page.locator('.workspace-mobile-dialog' if mobile else '.workspace-sidebar')
    nav.wait_for()
    targets = nav.locator('button:visible:enabled, a[href]:visible, summary:visible')
    count = targets.count()
    assert count and nav.get_by_role('link', name='Home', exact=True).is_visible()
    rows = []
    for index in range(count):
        target = targets.nth(index)
        for _ in range(60):
            if target.evaluate('e => e === document.activeElement'):
                break
            page.keyboard.press('Tab')
        state = target.evaluate("""e => {
            const s = getComputedStyle(e);
            return [e.matches(':focus-visible'), s.outlineStyle, parseFloat(s.outlineWidth),
                    parseFloat(s.outlineOffset), s.outlineColor, e.getAttribute('aria-label') || e.innerText];
        }""")
        visible, style, thickness, offset, color, label = state
        assert visible and style == 'solid' and thickness >= 2 and offset > 0, state
        background = nav.evaluate('e => getComputedStyle(e).backgroundColor')
        ratio = contrast(opaque(color), opaque(background))
        rows.append(dict(width=width, theme=theme, target=label, outline=opaque(color),
                         background=opaque(background), ratio=round(ratio, 4), passed=ratio >= 3))
    return rows


def audit(args):
    rows = []
    with sync_playwright() as pw, pw.chromium.launch(executable_path=args.chrome) as browser:
        for width, height in ((320, 740), (390, 844), (1366, 768)):
            for theme in ('light', 'dark'):
                page = browser.new_page(viewport=dict(width=width, height=height), color_scheme=theme,
                                        reduced_motion='reduce', service_workers='block')
                records = recovery_records()
                records.update({'routines': dict(items=[], next_before=None),
                                'version-control/branches': dict(items=[], initialized=False, partial=False),
                                'version-control/changes': dict(items=[], next_before=None),
                                f'missions/{MISSION}/tasks/{TASK}/native-run': None})
                unexpected = install(page, WORKSPACE, records=records, workspace_name='Demo')
                page.goto(f'{args.base_url.rstrip("/")}/workspaces/{WORKSPACE}/overview', wait_until='networkidle')
                rows.extend(measure(page, theme, width))
                assert not unexpected, unexpected
                page.close()
    Path(args.report).write_text(json.dumps(rows, indent=2) + '\n')
    failed = [row for row in rows if not row['passed']]
    print(len(rows), 'outlines checked,', len(failed), 'below 3:1')
    assert not failed, failed[:1]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:5173')
    parser.add_argument('--chrome')
    parser.add_argument('--report', default='navigation-contrast.json')
    audit(parser.parse_args())
