"""Production React, intercepted routine and presentation preference contracts only."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

from smoke_workspace_recovery_browser import WORKSPACE, recovery_records, install, preview_origin

RID = '00000000-0000-4000-8000-000000005501'
SECOND = '00000000-0000-4000-8000-000000005502'
SHA = 'a' * 64
ROOT = f'routines/{RID}'


def check(browser, base, out, width, height, theme):
    case = f'{width}-{theme}'
    page = browser.new_page(viewport=dict(width=width, height=height), color_scheme=theme, service_workers='block')
    page.set_default_timeout(6000)
    records = recovery_records()
    records['organization/agents'][0]['enabled'] = True
    agent_id = records['organization/agents'][0]['id']
    grants = [('POST', 'routines'), ('POST', 'routines/{rid}/review'), ('POST', 'routines/{rid}/pause'),
              ('POST', 'routines/{rid}/versions'), ('PUT', 'attention-preferences'),
              ('PUT', 'routine-attention/{rid}/read')]
    records['capabilities'].update(edit=True, manage=True, review=True, operations=[
        dict(method=m, route='/api/workspaces/{wid}/' + path) for m, path in grants])
    records.update({
        'routines': dict(items=[], next_before=None),
        'attention-preferences': dict(generation=0, show_optional=True),
        'routine-attention': dict(items=[
            dict(routine_id=RID, generation=3, kind='pause', cue='b'*64, read=False, present=True),
            dict(routine_id=SECOND, generation=4, kind='changes_required', cue='c'*64, read=False, present=True)
        ], next_after=None),
        ROOT + '/events': dict(items=[], next_before=None),
        ROOT + '/occurrences': dict(items=[], truncated=False),
    })
    errors = install(page, WORKSPACE, records=records, workspace_name='Automation')
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    writes = []

    def intercept(route):
        req = route.request
        if req.method == 'GET':
            return route.fallback()
        key = urlparse(req.url).path.removeprefix('/api/workspaces/' + WORKSPACE + '/')
        data = req.post_data_json
        writes.append((req.method, key, data))
        if key == 'routines':
            if len(writes) == 1:
                return route.abort()
            assert data == writes[0][2]
            draft = data['definition']
            assert draft['agent_id'] == agent_id and draft['execution_profile'] == 'automatic_schedule_native_v1'
            assert draft['confirm_automatic_provider_send']
            row = dict(id=RID, title=draft['title'], generation=1, latest_version=1, definition=draft, pins={},
                       version_sha256=SHA, state='draft', execution_blocker='ROUTINE_REVIEW_OR_NATIVE_PROFILE_REQUIRED',
                       schedule_preview=dict(items=[dict(local='2027-03-15T02:30:00-04:00', utc='2027-03-15T06:30:00Z')],
                                             skipped_gap_dates=['2027-03-14']))
            records[ROOT] = row
            records['routines']['items'] = [row]
            return route.fulfill(json={'routine_id': RID})
        if key in (ROOT + '/review', ROOT + '/pause', ROOT + '/versions'):
            row = records[ROOT]
            assert data['expected_generation'] == row['generation'] and data['expected_version_sha256'] == SHA
            if key.endswith('/versions'):
                return route.fulfill(status=409, json={'detail': 'Routine changed'})
            if key.endswith('/review'):
                assert data['decision'] == 'accepted'
                row.update(state='reviewed', execution_blocker='ROUTINE_AUTO_SCHEDULER_DISABLED')
                records[ROOT + '/occurrences']['items'] = [
                    dict(id='slot', routine_version=1, trigger_kind='schedule', state='recorded',
                         admission=dict(state='unknown', settlement_state='reserved', conversation_id='real-link'))]
            else:
                row.update(state='paused')
            row['generation'] += 1
            return route.fulfill(json={'routine_id': RID})
        optional, required = records['routine-attention']['items']
        if key == 'attention-preferences':
            assert data == dict(expected_generation=0, show_optional=False)
            optional.update(present=False)
            records[key].update(generation=1, show_optional=False)
            return route.fulfill(json=records[key])
        if key == f'routine-attention/{SECOND}/read':
            assert data == dict(cue=required['cue'])
            if required['generation'] == 4:
                required.update(generation=5, cue='d'*64)
                return route.fulfill(status=409, json={'detail': 'Routine attention changed'})
            required.update(read=True)
            return route.fulfill(json={'cue': required['cue'], 'read': True})
        route.fallback()

    page.route('**/api/**', intercept)
    page.goto(f'{base}/workspaces/{WORKSPACE}/goals')
    panel = page.locator('.routine-panel')

    def capture(name):
        assert not errors, errors
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (case, name)
        assert panel.evaluate('e=>e.scrollWidth<=e.clientWidth'), (case, name, 'panel')
        page.screenshot(path=out / f'{case}-{name}.png', animations='disabled')

    def button(name):
        return panel.get_by_role('button', name=name, exact=True)

    expect(panel).to_contain_text('No routines yet.')
    button('New draft').press('Enter')
    expect(panel.get_by_label('Title')).to_be_focused()
    panel.get_by_label('Title').fill('Review new source notes')
    panel.get_by_label('Objective').fill('Read the recorded notes.')
    panel.get_by_label('Output contract').fill('Summarize in a paragraph.')
    panel.get_by_role('combobox', name='Agent', exact=True).select_option(agent_id)
    panel.get_by_label('Execution profile').select_option('automatic_schedule_native_v1')
    consent = panel.get_by_label('Authorize scheduled native')
    consent.check()
    panel.get_by_label('Local time').fill('02:30')
    panel.get_by_label('Start date').fill('2027-03-14')
    panel.get_by_label('IANA time zone').fill('Unsupported/Zone')
    consent.check()
    panel.get_by_label('Confirm this definition').check()
    button('Record draft version').press('Enter')
    expect(panel.get_by_role('alert')).to_contain_text('Enter an IANA time zone')
    assert not writes
    panel.get_by_label('IANA time zone').fill('America/New_York')
    expect(consent).not_to_be_checked()
    consent.check()
    panel.get_by_label('Confirm this definition').check()
    button('Record draft version').press('Enter')
    expect(panel.get_by_role('alert')).to_contain_text('Connection lost')
    expect(panel.get_by_label('Title')).to_have_value('Review new source notes')
    button('Record draft version').press('Enter')
    expect(panel).to_contain_text('Skipped DST gap')
    expect(panel).to_contain_text('No recorded occurrences.')
    panel.get_by_text('Schedule preview').scroll_into_view_if_needed()
    capture('review')
    panel.get_by_label('Decision note').fill('Checked the exact schedule and allowance.')
    button('Approve exact schedule for automatic admission').press('Enter')
    expect(panel).to_contain_text('operator has disabled automatic scheduling')
    expect(panel).to_contain_text('Outcome unknown')
    expect(panel.get_by_role('link', name='Inspect recorded native Run')).to_have_attribute(
        'href', f'/workspaces/{WORKSPACE}/conversations/real-link')
    panel.get_by_label('Decision note').fill('Stop future admissions.')
    button('Pause (owner only)').press('Enter')
    expect(panel).to_contain_text('Paused. New slots cannot start.')
    button('New version (owner only)').press('Enter')
    expect(button('Refresh')).to_be_disabled()
    panel.get_by_label('Title').fill('Edited source review')
    consent.check()
    panel.get_by_label('Confirm this definition').check()
    button('Record draft version').press('Enter')
    expect(panel.get_by_role('alert')).to_contain_text('Routine changed')
    expect(panel.get_by_label('Title')).to_have_value('Edited source review')
    button('Cancel').press('Enter')
    button('My routine updates').press('Enter')
    updates = panel.get_by_role('region', name='My routine updates')
    expect(updates.get_by_text('Paused', exact=False)).to_be_visible()
    updates.get_by_label('Show optional routine updates').press('Space')
    expect(updates).not_to_contain_text('Paused')
    expect(updates).to_contain_text('Changes requested')
    button('Mark as read').press('Enter')
    expect(panel.get_by_role('alert')).to_contain_text('Routine attention changed')
    expect(button('Mark as read')).to_be_enabled()
    button('Mark as read').press('Enter')
    expect(updates).to_contain_text('· Read')
    button('My routine updates').press('Enter')
    expect(updates).to_contain_text('· Read')
    expect(updates.get_by_role('listitem')).to_have_count(1)
    updates.evaluate("e=>e.scrollIntoView({block:'center'})")
    capture('updates')
    assert len(writes) == 8, writes
    page.close()
    print(case, 'passed', flush=True)
    return dict(width=width, height=height, theme=theme, status='PASS', intercepted_writes=len(writes))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', required=True)
    parser.add_argument('--chrome')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    preview_origin(args.base_url)
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chrome)
        results = [check(browser, args.base_url.rstrip('/'), args.output, w, h, theme)
                   for w, h in [(320, 740), (390, 844), (1366, 768)] for theme in ['light', 'dark']]
        browser.close()
        (args.output / 'routines.json').write_text(json.dumps(results, indent=2) + '\n')
