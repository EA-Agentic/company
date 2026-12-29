"""Measure live observer registration and remounted Assistant attachment behavior."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sys

from playwright.sync_api import expect

ROOT = Path("docs/acceptance/design-next/cfffa4c/fixtures")
prior = runpy.run_path(str(ROOT / "assistant_observer.py"))
source = Path("scripts/smoke_workspace_assistant_browser.py")
snapshot = prior["snapshot"]
native_zoom = prior["click_native_zoom"]
observer = """(() => {
    const active = new WeakMap();
    const counts = new WeakMap();
    const Native = window.ResizeObserver;
    window.ResizeObserver = class extends Native {
        constructor(callback) {
            super((entries, instance) => {
                for (const {target} of entries) {
                    if (instance.isFit) counts.set(target, (counts.get(target) || 0) + 1);
                }
                callback(entries, instance);
            });
            this.isFit = false;
            this.targets = new Set();
        }
        observe(target, ...args) {
            if (target.matches('.conversation-content') && target.closest('.assistant-desk'))
                this.isFit = true;
            if (this.isFit) {
                this.targets.add(target);
                if (!active.has(target)) active.set(target, new Set());
                active.get(target).add(this);
            }
            return super.observe(target, ...args);
        }
        unobserve(target) {
            this.targets.delete(target);
            active.get(target)?.delete(this);
            return super.unobserve(target);
        }
        disconnect() {
            for (const target of this.targets) active.get(target)?.delete(this);
            this.targets.clear();
            return super.disconnect();
        }
    };
    window.__p07Observation = (element) => {
        const registrations = active.get(element)?.size || 0;
        return {observed: registrations > 0, registrations, connected: element.isConnected,
                callbackCount: counts.get(element) || 0};
    };
})()"""
profiles = [(390, 440), (320, 440), (844, 390), (390, 360), (390, 225), (1366, 768)]
draft = "Retain the sampled follow-up\nORDER-SAMPLE-SKU-1"
rows = []


def settled(page, stage, row):
    state = snapshot(page)
    row["geometry"][stage] = state
    return state


def refresh(page):
    page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")


def active_form(page, form):
    expect(form).to_have_count(1)
    page.wait_for_function(
        """() => { const form = document.querySelector('.assistant-composer');
                   return form && window.__p07Observation(form).registrations === 1; }""")
    return form.element_handle()


def attachment_cycle(page, form, field, send, png, row, phase, strict, initial_focus):
    if initial_focus:
        expect(field).to_be_focused()
    before = settled(page, phase + "-before", row)
    file_input = form.locator("input[type=file]")
    remove = form.get_by_role("button", name="Remove order.png")
    file_input.set_input_files({"name":"order.png", "mimeType":"image/png", "buffer":png})
    expect(remove).to_be_visible()
    added = settled(page, phase + "-attached", row)
    expect(field).to_have_value(draft)
    if initial_focus and not (added["textareaFocused"] and added["textareaVisible"]):
        row["errors"].append(f"{phase}: focused textarea is clipped or lost focus")
    if strict and not (added["textareaVisible"] and added["saveVisible"] and added["pointerHitsSave"]):
        row["errors"].append(f"{phase}: textarea or Save request is clipped or occluded")
    if not added["observedComposer"]["observed"]:
        row["errors"].append(f"{phase}: mounted form has no active fit observer")
    if added["observedComposer"]["callbackCount"] <= before["observedComposer"]["callbackCount"]:
        row["errors"].append(f"{phase}: PNG insertion did not notify the active observer")
    if phase.endswith("first"):
        screenshot = args.output / f'{row["case"]}-{row["theme"]}-{phase}.png'
        page.screenshot(path=screenshot, animations="disabled")
        row["screenshots"][screenshot.name] = hashlib.sha256(screenshot.read_bytes()).hexdigest()
    remove.click()
    expect(remove).to_have_count(0)
    removed = settled(page, phase + "-removed", row)
    expect(field).to_have_value(draft)
    if removed["observedComposer"]["callbackCount"] <= added["observedComposer"]["callbackCount"]:
        row["errors"].append(f"{phase}: PNG removal did not notify the active observer")
    if strict and not (removed["saveVisible"] and removed["pointerHitsSave"]):
        row["errors"].append(f"{phase}: Save request is occluded after removal")


def probe(page, theme, png, writes):
    row = {"case": args.case, "theme": theme, "status": "FAIL", "geometry": {}, "errors": [], "screenshots": {}}
    form = page.locator(".assistant-composer")
    field = form.get_by_role("textbox", name="Message the Assistant")
    send = form.get_by_role("button", name="Save request", exact=True)
    before_writes = list(writes)
    strict = args.case in {"390x440","320x440","844x390","1366x768"}
    try:
        # The retained journey has just reloaded the existing conversation.
        current = active_form(page, form)
        original_url = page.url
        field.fill(draft)
        if args.case.startswith("zoom-"):
            native_zoom(page, int(args.case.split("-")[1]))
        else:
            width, height = (int(value) for value in args.case.split("x"))
            page.set_viewport_size({"width":width,"height":height})
        for case in ("reload", "remount"):
            if case == "remount":
                refresh(page)
                page.wait_for_function("(form) => !form.isConnected", arg=current)
                row["old_form_after_refresh"] = current.evaluate("node => window.__p07Observation(node)")
                assert row["old_form_after_refresh"]["registrations"] == 0
                current = active_form(page, form)
                row["draft_survived_same_editor_refresh"] = field.input_value() == draft
                if not row["draft_survived_same_editor_refresh"]:
                    row["draft_after_refresh"] = "empty" if field.input_value() == "" else "different"
                    row["errors"].append("Same identity and editor permission refresh cleared the unsent draft.")
                    # Continue measuring the replacement independently of the draft loss.
                    field.fill(draft)
                else:
                    field.focus()
            attachment_cycle(page, form, field, send, png, row, case+"-first", strict, True)
            attachment_cycle(page, form, field, send, png, row, case+"-reattach", strict, False)

        for _ in range(35):
            if send.evaluate("element => element === document.activeElement"):
                break
            page.keyboard.press("Tab")
        final = settled(page, "keyboard", row)
        assert final["saveFocused"] and final["saveVisible"] and final["pointerHitsSave"], "Keyboard Save request is unavailable"
        row["transcript"] = page.locator(".conversation-transcript").evaluate("""element => {
            const start = element.scrollTop;
            element.scrollTop = start > 0 ? 0 : element.scrollHeight;
            const moved = element.scrollTop;
            element.scrollTop = start;
            return {start,moved,clientHeight:element.clientHeight,height:element.scrollHeight};
        }""")
        if row["transcript"]["height"] > row["transcript"]["clientHeight"]:
            assert row["transcript"]["start"] != row["transcript"]["moved"]

        # Hold the same identity in read-only mode long enough to inspect the absent editor.
        def viewer(route):
            assert route.request.method == "GET"
            route.fulfill(json={"mode":"local","role":"viewer","edit":False,
                               "review":False,"manage":False,"operations":[]})
        page.route("**/capabilities", viewer)
        try:
            refresh(page)
            expect(page.get_by_text("Editor access is required to send a request.")).to_be_visible()
            expect(form).to_have_count(0)
            row["old_form_while_denied"] = current.evaluate("node => window.__p07Observation(node)")
            assert row["old_form_while_denied"]["registrations"] == 0
        finally:
            page.unroute("**/capabilities", viewer)
            refresh(page)
        active_form(page, form)
        expect(field).to_have_value("")
        expect(page).to_have_url(original_url)
        row["draft_cleared_on_actual_denial"] = True
        assert writes == before_writes
        row["writes_during_probe"] = 0
    except Exception as error:
        row["errors"].append(f"{type(error).__name__}: {str(error).splitlines()[0]}")
    finally:
        if args.case.startswith("zoom-"):
            native_zoom(page, 1)
        else:
            page.set_viewport_size({"width":390,"height":900})
        row["status"] = "FAIL" if row["errors"] else "PASS"
        rows.append(row)
        (args.output/"matrix.json").write_text(json.dumps(rows, indent=2)+"\n")
    field.fill("Follow up on the work")


def run_case(theme, case):
    args.case = case
    text = source.read_text()
    themes = 'for width, theme in ((1360, "light"), (390, "light"), (390, "dark")):'
    assert text.count(themes) == 1
    text = text.replace(themes, f'for width, theme in ((390, {theme!r}),):')
    first = text.index("            if width == 390:\n                page.set_viewport_size")
    last = text.index('            page.locator(\'.assistant-composer input[type=file]\').set_input_files({\n                "name":"evidence.txt"', first)
    text = text[:first]+"            probe(page, theme, PNG, writes)\n"+text[last:]
    marker = '            page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=theme)'
    assert text.count(marker) == 1
    native = case.startswith("zoom-")
    target = marker.replace('viewport={"width": width, "height": 900}', 'no_viewport=True') if native else marker
    text = text.replace(marker, target+"\n            page.add_init_script("+repr(observer)+")")
    launch = "playwright.chromium.launch(headless=True, executable_path=chrome)"
    assert text.count(launch) == 1
    text = text.replace(launch, f"""playwright.chromium.launch(headless={not native}, executable_path=chrome,
        chromium_sandbox=True, args=['--window-size=1280,900','--window-position=0,0',
        '--disable-background-networking','--no-proxy-server','--password-store=basic',
        '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])""")
    namespace = {"__name__":"retained_assistant_fixture","__file__":str(source),"probe":probe}
    exec(compile(text,str(source),"exec"),namespace)
    namespace["run"](args.base_url, args.chrome, args.output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url",required=True)
    parser.add_argument("--chrome",default="/usr/bin/google-chrome")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--theme",choices=("light","dark"),required=True)
    parser.add_argument("--only", metavar="WIDTHxHEIGHT")
    parser.add_argument("--native-zoom",action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    cases = [args.only] if args.only else (
        ["zoom-2","zoom-4"] if args.native_zoom else [f"{width}x{height}" for width,height in profiles])
    for case in cases:
        previous = len(rows)
        try:
            run_case(args.theme, case)
        except Exception as error:
            message = f"Retained journey: {type(error).__name__}: {str(error).splitlines()[0]}"
            if len(rows) == previous:
                rows.append(dict(case=case,theme=args.theme,status="FAIL",geometry={},screenshots={},errors=[message]))
            else:
                rows[-1]["errors"].append(message)
                rows[-1]["status"] = "FAIL"
            (args.output/"matrix.json").write_text(json.dumps(rows, indent=2)+"\n")
    print(json.dumps({status: sum(x["status"]==status for x in rows) for status in ("PASS","FAIL")}))
    sys.exit(int(any(row["status"]=="FAIL" for row in rows)))
