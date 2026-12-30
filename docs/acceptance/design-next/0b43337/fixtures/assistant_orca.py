"""Observe real Orca and native Tab after a synthetic Assistant draft remount."""
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time

from playwright.sync_api import expect, sync_playwright

OUT = Path(sys.argv[1])
THEME = os.environ["P07_THEME"]
BASE = "http://127.0.0.1:5204"
helpers = runpy.run_path("docs/acceptance/design-next/8244a4b/fixtures/command_orca.py")
matrix = runpy.run_path(str(Path(__file__).with_name("real_matrix.py")))
fixture = json.loads((OUT / "preview-workspaces.json").read_text())
route = f'{BASE}/workspaces/{fixture["workspace"]}/assistant/{fixture["conversation"]}'
mark, utterances, key = (helpers[name] for name in ("time_mark", "utterances", "key"))
result = {"theme": THEME, "role": "disposable Local operator", "status": "FAIL", "human_participants": 0}
orca = subprocess.Popen(
    ["orca", "-u", str(OUT / "orca-prefs"), "--debug-file", str(OUT / "orca-debug.log"),
     "-e", "speech", "-d", "braille"],
    stdout=(OUT / "orca-process.log").open("w"), stderr=subprocess.STDOUT,
)
try:
    with sync_playwright() as pw, pw.chromium.launch(
        headless=False, executable_path="/usr/bin/google-chrome", chromium_sandbox=True,
        args=["--force-renderer-accessibility", "--window-size=520,700", "--no-first-run",
              "--disable-background-networking", "--password-store=basic", "--no-proxy-server",
              "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]
    ) as browser:
        result["browser"] = browser.version
        page = browser.new_page(viewport={"width":390,"height":440}, color_scheme=THEME, service_workers="block")
        page.add_init_script(matrix["observer"])
        seen = []

        def guard(resource):
            request = resource.request
            if request.url.startswith(BASE + "/") and request.method in {"GET", "HEAD"}:
                resource.continue_()
            else:
                seen.append(request.method)
                resource.abort()

        page.route("**/*", guard)
        page.goto(route, wait_until="domcontentloaded")
        field = page.get_by_role("textbox", name="Message the Assistant")
        form = page.locator(".assistant-composer")
        send = page.get_by_role("button", name="Save request", exact=True)
        expect(field).to_be_editable(timeout=15000)
        page.bring_to_front()
        windows = subprocess.check_output(["xdotool", "search", "--onlyvisible", "--class", "chrome"], text=True).split()
        subprocess.run(["xdotool", "windowfocus", "--sync", windows[-1]], check=True, timeout=6)
        field.fill(matrix["DRAFT"])
        matrix["attachment"](page)
        old = form.element_handle()
        field.evaluate("(node, selection) => node.setSelectionRange(...selection)", matrix["SELECTION"])
        page.wait_for_timeout(1600)
        assert orca.poll() is None, "A competing screen reader prevented dedicated Orca startup"
        remount_start = mark()
        page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
        page.wait_for_function("(node) => !node.isConnected", arg=old)
        expect(field).to_be_focused()
        assert matrix["selection"](field) == matrix["SELECTION"]
        assert matrix["attachment_bytes"](page) == sha256(matrix["PNG"]).hexdigest()
        assert matrix["snapshot"](page)["pointerHitsSave"]
        page.wait_for_timeout(1500)
        remount_end = mark()
        query_start = mark()
        key("KP_Enter")
        page.wait_for_timeout(1700)
        query_end = mark()
        keyboard_start = mark()
        for _ in range(50):
            if send.evaluate("node => node === document.activeElement"):
                break
            key("Tab")
            page.wait_for_timeout(150)
        expect(send).to_be_focused()
        page.wait_for_timeout(1300)
        keyboard_end = mark()
        assert not seen
        screenshot = OUT / f"{THEME}-assistant-orca-save.png"
        page.screenshot(path=screenshot, animations="disabled")
        result.update(native_tab=True, selection_restored=True, exact_png=True, unexpected_writes=len(seen),
                      screenshot={"name":screenshot.name,"sha256":sha256(screenshot.read_bytes()).hexdigest()})
except Exception as error:
    result["error"] = f"{type(error).__name__}: {str(error).splitlines()[0] or 'Assertion failed'}"
finally:
    orca.terminate()
    orca.wait(timeout=10)
if "error" not in result:
    editor = utterances(remount_start, remount_end)
    save = utterances(keyboard_start, keyboard_end)
    queried = utterances(query_start, query_end)
    result["orca_editor_automatic_label"] = any("message the assistant" in item.lower() for item in editor)
    result["orca_editor_where_am_i_label"] = any("message the assistant" in item.lower() for item in queried)
    result["orca_save_label"] = any("save request" in item.lower() for item in save)
    result["status"] = "PASS" if (result["orca_editor_automatic_label"] or result["orca_editor_where_am_i_label"]) and result["orca_save_label"] else "FAIL"
(OUT / "assistant-orca.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
sys.exit(result["status"] != "PASS")
