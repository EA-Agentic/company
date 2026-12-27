"""Mount the real evaluation panel with synthetic reads and no network access."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


def check(page):
    def field(name):
        return page.get_by_role('textbox', name=name, exact=True)

    def button(name):
        return page.get_by_role('button', name=name, exact=True)

    run = field('Evaluation review note')
    run.fill('Review this receipt')
    expect(button('Review exact evaluation')).to_be_disabled()
    expect(button('Request evaluation changes')).to_be_enabled()
    page.get_by_text('Stop this suite version').click()
    expect(field('Reason')).to_have_value('')
    expect(button('Stop future use')).to_be_disabled()
    field('Reason').fill('Only stop this specific suite')
    selector = page.get_by_role('combobox', name='Suite version')
    selector.select_option('pending')
    suite = field('Suite review note')
    expect(suite).to_have_value('')
    suite.fill('Review this suite')
    expect(run).to_have_value('Review this receipt')
    selector.select_option('another')
    expect(suite).to_have_value('')
    expect(button('Review exact suite')).to_be_disabled()
    expect(run).to_have_value('Review this receipt')
    button('Refresh evaluation').click()
    expect(page.get_by_text('receipt-1')).to_be_visible()
    expect(run).to_have_value('')
    expect(button('Request evaluation changes')).to_be_disabled()
    expect(page.get_by_text('Required checks block acceptance.', exact=False)).to_be_visible()
    run.fill('Draft for the second receipt')
    button('Refresh evaluation').click()
    expect(page.get_by_text('Evaluation candidate changed.', exact=False)).to_be_visible()
    expect(run).to_have_count(0)
    expect(button('Review exact evaluation')).to_have_count(0)
    expect(button('Request evaluation changes')).to_have_count(0)
    button('Refresh evaluation').click()
    expect(page.get_by_text('receipt-3')).to_be_visible()
    expect(run).to_have_value('')
    button('Refresh evaluation').click()
    expect(page.get_by_text('Fixture refresh unavailable.')).to_be_visible()
    expect(run).to_have_count(0)
    button('Refresh evaluation').click()
    expect(page.get_by_text('receipt-4')).to_be_visible()
    expect(run).to_have_value('')
    expect(button('Request evaluation changes')).to_be_disabled()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--chrome')
    args = parser.parse_args()
    web = Path(__file__).resolve().parents[1] / 'apps/web'
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        script = Path(tmp) / 'panel.js'
        subprocess.run(['node_modules/.bin/esbuild', 'tests/fixtures/evaluation-drafts.jsx',
                        '--bundle', '--jsx=automatic', '--outfile=' + str(script)], cwd=web, check=True)
        with pw.chromium.launch(executable_path=args.chrome) as browser:
            page = browser.new_page(service_workers='block')
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.route('**/*', lambda route: route.abort())
            page.set_content('<div id="root"></div>')
            page.add_script_tag(path=str(script))
            assert not errors, errors
            check(page)
            assert not errors, errors
            print('PASS independent suite, stop and evaluation drafts')
