"""Re-run the retained command check and capture the message before Escape."""
from pathlib import Path
import sys

source = Path(__file__).resolve().parents[2] / "fixtures" / "interaction_checks.py"

def command_probe(text):
    profiles = '("guidance","commands","relationships","skill","memory","patch","model","disabled","capacity-light","capacity-dark")'
    before_escape = '        search.press("Escape")\n        expect(trigger).to_be_focused()'
    assert text.count(profiles) == 1
    assert text.count(before_escape) == 1
    return (text.replace(profiles, '("commands",)')
        .replace(before_escape,
            '        page.evaluate("d=>window.fixture.denialVisibleBeforeEscape=d",denied)\n'
            '        page.screenshot(path=str(command_capture), animations="disabled")\n'
            + before_escape)
        .replace('def browser_check(page, kind):', 'def browser_check(page, kind, command_capture):')
        .replace('browser_check(page,profile)',
            'browser_check(page,profile,args.out/"screenshots"/"command-denial-before-escape.png")'))

if __name__ == "__main__":
    sys.argv[0] = str(source)
    exec(compile(command_probe(source.read_text()), str(source), "exec"),
         {"__name__": "__main__", "__file__": str(source)})
