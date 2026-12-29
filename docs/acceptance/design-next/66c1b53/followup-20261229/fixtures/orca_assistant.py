"""Measure actual Orca utterances on a private X display using a disposable app."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from playwright.sync_api import expect, sync_playwright

root = Path(sys.argv[1])
origin = "http://127.0.0.1:5173"
fixture = json.loads((root / "preview-workspaces.json").read_text())["populated"]
debug_log = root / "orca-debug.log"
tasks = []
runtime = {"chrome": subprocess.check_output(["google-chrome", "--version"], text=True).strip(),
           "orca": subprocess.check_output(["orca", "--version"], text=True).strip(),
           "viewport": {}, "browser_sandbox_requested": True, "keyboard_input": "native X11",
           "speech_source": "Orca runtime debug speech output", "human_participants": 0}
orca = subprocess.Popen(
    ["orca", "-u", str(root / "orca-prefs"), "--debug-file", str(debug_log), "-e", "speech", "-d", "braille"],
    stdout=(root / "orca-process.log").open("w"), stderr=subprocess.STDOUT,
)
failure = None

def key(sequence):
    subprocess.run(["xdotool", "key", "--clearmodifiers", sequence], check=True, timeout=5)

def keyboard_focus(page, locator):
    for _ in range(60):
        if locator.evaluate("(el) => el === document.activeElement"):
            return
        key("Tab")
        time.sleep(0.10)
    raise RuntimeError("The target is not reachable by Tab in the tested sequence.")

def collect(page, name, locator, role=None):
    expect(locator).to_be_focused(timeout=3000)
    item = {"step": name, "focused": True}
    if role:
        item["expected_name"] = role
    tasks.append(item)
    page.wait_for_timeout(900)

try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=False, chromium_sandbox=True, executable_path="/usr/bin/google-chrome",
            args=["--force-renderer-accessibility", "--window-size=410,850", "--no-first-run",
                  "--no-default-browser-check", "--disable-background-networking", "--no-proxy-server", "--password-store=basic",
                  "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
        )
        page = browser.new_page(viewport={"width":390,"height":740}, color_scheme="dark",
                                reduced_motion="reduce", service_workers="block")
        page.add_init_script("localStorage.setItem('agentic-company:appearance','dark')")
        page.route("**/*", lambda route: route.continue_()
                   if route.request.method == "GET" and route.request.url.startswith(origin + "/")
                   else route.abort())
        page.goto(f"{origin}/workspaces/{fixture}/overview", wait_until="networkidle")
        expect(page.get_by_role("heading", name="Work in focus")).to_be_visible(timeout=7000)
        runtime["viewport"] = page.evaluate("()=>({width:innerWidth,height:innerHeight,dpr:devicePixelRatio})")
        page.bring_to_front()
        window = subprocess.check_output(["xdotool","search","--onlyvisible","--class","chrome"],text=True).split()[-1]
        subprocess.run(["xdotool","windowfocus","--sync",window], check=True,timeout=5)
        page.wait_for_timeout(3000)
        nav = page.get_by_role("button", name="Open workspace navigation")
        keyboard_focus(page, nav)
        collect(page, "drawer trigger receives keyboard focus", nav, "Open workspace navigation")
        key("Return")
        close = page.get_by_role("button", name="Close sections")
        collect(page, "drawer opens and moves focus to close", close, "Close sections")
        key("Tab")
        page.wait_for_timeout(600)
        assert not close.evaluate("(el)=>el === document.activeElement")
        key("Shift+Tab")
        collect(page, "reverse traversal returns to drawer start", close, "Close sections")
        key("Escape")
        collect(page, "Escape closes drawer and returns focus", nav, "Open workspace navigation")
        key("Control_L+k")
        search = page.get_by_role("combobox", name="Find a page or action")
        collect(page, "keyboard shortcut opens command search", search, "Find a page or action")
        subprocess.run(["xdotool","type","--clearmodifiers","Assistant"],check=True,timeout=5)
        expect(page.get_by_role("option").filter(has_text="Assistant").first).to_be_visible(timeout=3000)
        page.wait_for_timeout(700)
        key("Escape")
        collect(page, "Escape closes command search and returns focus", nav, "Open workspace navigation")
        key("Control_L+k")
        collect(page, "command search opens for navigation", search, "Find a page or action")
        subprocess.run(["xdotool", "type", "--clearmodifiers",  "Assistant Assistant"], check=True, timeout=5)
        expect(search).to_have_value("Assistant Assistant", timeout=4000)
        expect(page.get_by_role("option", name="Assistant Assistant Page", exact=True)).to_be_visible(timeout=4000)
        expect(search).to_have_attribute("aria-activedescendant", "workspace-command-page:assistant", timeout=4000)
        page.wait_for_timeout(650)
        key("Down")
        key("Return")
        page.wait_for_url("**/assistant", timeout=7000)
        composer = page.get_by_role("textbox", name="Message the Assistant")
        keyboard_focus(page, composer)
        collect(page, "Assistant route and composer reachable from the command menu", composer, "Message the Assistant")
        fname = "orca-mobile-assistant.png"
        page.screenshot(path=str(root / fname), animations="disabled")
        runtime["screenshot_sha256"] = hashlib.sha256((root / fname).read_bytes()).hexdigest()
        page.wait_for_timeout(1500)
        runtime["orca_alive_after_keys"] = orca.poll() is None
        browser.close()
except Exception as error:
    failure = f"{type(error).__name__}: {str(error).splitlines()[0][:240]}"
finally:
    if orca.poll() is None:
        orca.terminate()
        try:
            orca.wait(timeout=6)
        except subprocess.TimeoutExpired:
            orca.kill()
            orca.wait(timeout=6)
rows = debug_log.read_text(errors="replace").splitlines() if debug_log.exists() else []
utterances = [m.group(1) for row in rows if (m := re.search(r"SPEECH OUTPUT: '(.*?)'",row))]
markers = ("Open workspace navigation", "Close sections", "Find a page or action", "result", "Message the Assistant")
matching = [{ "marker": marker, "observed": sum(marker.casefold() in u.casefold() for u in utterances) }
            for marker in markers]
print(json.dumps({"runtime":runtime,"steps":tasks,"speech_events":len(utterances),"marker_counts":matching,
    "status":"PASS" if not failure and all(x["observed"] for x in matching) else "PARTIAL" if tasks else "BLOCKED",
    "issue":failure, "audio_backend":"isolated Speech Dispatcher dummy module","scope":"Orca speech log evidence on synthetic data. Human comprehension and full keyboard journeys remain separate."},indent=2))
