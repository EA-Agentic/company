"""Verify retained denial feedback on the production build with native input and Orca."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import STAMP, install, records_for

SECOND = "12345678-1234-4123-8123-123456789abd"
DENIAL = "This command is no longer available in this workspace."
NO_RESULTS = "No matching pages or actions."
BASE = os.environ.get("P07_BASE_URL", "http://127.0.0.1:5191")
THEME = os.environ.get("P07_THEME", "light")
OUT = Path(sys.argv[1])
LOG = OUT / "orca-debug.log"
fixture_editor = {"mode": "local", "role": "operator", "edit": True, "review": True, "manage": False, "operations": []}
fixture_viewer = dict(fixture_editor, role="viewer", edit=False, review=False)
workspace_a = f"{BASE}/workspaces/{WORKSPACE}/overview"
workspace_b = f"{BASE}/workspaces/{SECOND}/overview"


def time_mark():
    from datetime import datetime
    now = datetime.now()
    return now.hour * 3600 + now.minute * 60 + now.second + now.microsecond / 1e6


def utterances(start, stop):
    """Classify timestamped speech after Orca closes and flushes its debug stream."""
    if not LOG.exists():
        return []
    found = []
    for line in LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        if " - SPEECH OUTPUT: '" not in line:
            continue
        stamp, text = line.split(" - SPEECH OUTPUT: '", 1)
        time_match = re.fullmatch(r"(\d{2}):(\d{2}):(\d{2}\.\d+)", stamp)
        if time_match:
            hh, mm, ss = time_match.groups()
            mark = int(hh) * 3600 + int(mm) * 60 + float(ss)
            elapsed = (mark - start) % 86400
            if elapsed <= (stop - start) % 86400:
                found.append(text.split("'")[0])
    return found


def key(value):
    subprocess.run(["xdotool", "key", "--clearmodifiers", value], check=True, timeout=5)


def type_value(text):
    subprocess.run(["xdotool", "type", "--clearmodifiers", "--delay", "45", text], check=True, timeout=6)


def focus_by_tab(locator):
    for _ in range(45):
        if locator.evaluate("(el) => el === document.activeElement"):
            return
        key("Tab")
        time.sleep(0.08)
    raise AssertionError("Native Tab did not reach the workspace navigation trigger.")


def capture(page, name):
    path = OUT / f"{THEME}-{name}.png"
    page.screenshot(path=str(path), animations="disabled")
    return {"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def run():
    assert urlparse(BASE).hostname == "127.0.0.1"
    assert THEME in {"light", "dark"}
    results, captures, authority_reads, speech_windows, rejected, errors = [], [], [], [], [], []
    orca = subprocess.Popen(
        ["orca", "-u", str(OUT / "orca-prefs"), "--debug-file", str(LOG), "-e", "speech", "-d", "braille"],
        stdout=(OUT / "orca-process.log").open("w"), stderr=subprocess.STDOUT,
    )
    failure = None
    runtime = {}
    started = time.monotonic()
    try:
        with sync_playwright() as pw:
            with pw.chromium.launch(
                headless=False, chromium_sandbox=True, executable_path="/usr/bin/google-chrome",
                args=["--force-renderer-accessibility", "--window-size=410,850", "--no-first-run",
                      "--disable-background-networking", "--password-store=basic", "--no-proxy-server",
                      "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
            ) as browser:
                runtime = {"browser": browser.version, "sandbox_requested": True, "width": 390, "height": 740}
                page = browser.new_page(viewport={"width": 390, "height": 740}, color_scheme=THEME,
                                        reduced_motion="reduce", service_workers="block")
                page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{THEME}')")
                page.on("pageerror", lambda e: errors.append(type(e).__name__))
                records = recovery_records()
                records["capabilities"] = fixture_editor
                names = {WORKSPACE: "Command recovery workspace", SECOND: "Read-only second workspace"}
                ws_rows = [{"id": uid, "name": label, "description": "Synthetic command fixture",
                            "created_at": STAMP, "blueprint_id": "fixture-company"} for uid, label in names.items()]
                secondary = records_for(SECOND)
                secondary.update({"capabilities": fixture_viewer, "projects": {"items": [], "next_cursor": None}})
                unexpected = install(page, WORKSPACE, records=records, workspace_name=names[WORKSPACE])
                end = f"/api/workspaces/{WORKSPACE}"

                def fixture(route):
                    req = route.request
                    url = urlparse(req.url)
                    if not req.url.startswith(BASE + "/") or req.method not in {"GET", "HEAD"}:
                        rejected.append({"method": req.method, "local": req.url.startswith(BASE + "/")})
                        return route.abort()
                    if url.path == "/api/workspaces":
                        return route.fulfill(json=ws_rows)
                    if url.path == end:
                        return route.fulfill(json=ws_rows[0])
                    if url.path == end + "/capabilities":
                        role = records["capabilities"]["role"]
                        authority_reads.append({"workspace": "primary", "role": role})
                        return route.fulfill(json=records["capabilities"])
                    prefix = f"/api/workspaces/{SECOND}"
                    if url.path == prefix:
                        return route.fulfill(json=ws_rows[1])
                    if url.path.startswith(prefix + "/"):
                        suffix = url.path.removeprefix(prefix + "/")
                        if suffix == "capabilities":
                            authority_reads.append({"workspace": "secondary", "role": "viewer"})
                        if suffix in secondary:
                            return route.fulfill(json=secondary[suffix])
                        unexpected.append(url.path)
                        return route.fulfill(status=503, json={"detail": "Read is outside the secondary fixture"})
                    return route.fallback()

                page.route("**/*", fixture)
                page.route_web_socket("**/*", lambda ws: (rejected.append({"method": "WEBSOCKET"}), ws.close()))
                page.goto(workspace_a, wait_until="networkidle")
                expect(page.get_by_role("heading", name="Work in focus")).to_be_visible(timeout=9000)
                page.bring_to_front()
                wid = subprocess.check_output(["xdotool", "search", "--onlyvisible", "--class", "chrome"],
                                              text=True).split()[-1]
                subprocess.run(["xdotool", "windowfocus", "--sync", wid], check=True, timeout=5)
                page.wait_for_timeout(2000)
                opener = page.get_by_role("button", name="Open workspace navigation")
                focus_by_tab(opener)
                search = page.get_by_role("combobox", name="Find a page or action")
                dialog = page.get_by_role("dialog", name="Find a page or action")
                denial = dialog.get_by_role("alert", name="")
                option = dialog.get_by_role("option").filter(has_text="Create a task")

                def open_search(query):
                    key("Control_L+k")
                    expect(search).to_be_focused(timeout=4000)
                    type_value(query)
                    expect(search).to_have_value(query, timeout=5000)

                for method in ("keyboard", "pointer"):
                    query_start = time_mark()
                    open_search("Create a task")
                    expect(option).to_be_visible(timeout=5000)
                    expect(dialog.get_by_role("status").filter(has_text="1 result.")).to_have_count(1)
                    page.wait_for_timeout(900)
                    start = time_mark()
                    reads = len(authority_reads)
                    records["capabilities"] = fixture_viewer
                    if method == "pointer":
                        option.click()
                    else:
                        key("Return")
                    empty = dialog.get_by_role("status").filter(has_text=NO_RESULTS)
                    expect(empty).to_be_visible(timeout=8000)
                    expect(option).to_have_count(0)
                    expect(denial).to_have_text(DENIAL)
                    expect(denial).to_be_visible()
                    expect(search).to_be_focused()
                    expect(page).to_have_url(workspace_a)
                    # Both selection reauthorization and the notified global refresh must finish.
                    assert authority_reads[reads:].count({"workspace": "primary", "role": "viewer"}) >= 2
                    page.wait_for_timeout(1800)
                    expect(denial).to_be_visible()
                    captures.append(capture(page, f"{method}-denial"))
                    speech_windows.append((method, query_start, start, time_mark()))
                    results.append({"case": f"{method}-denial-persists", "status": "PASS",
                                    "focused_search": True, "new_route": False, "capability_refresh": True})
                    if method == "keyboard":
                        key("Control_L+a")
                        type_value("Projects")
                        expect(search).to_have_value("Projects")
                        expect(denial).to_have_count(0)
                        expect(dialog.get_by_role("option").filter(has_text="Projects")).to_be_visible()
                        page.wait_for_timeout(850)

                    key("Escape")
                    expect(dialog).to_be_hidden()
                    expect(opener).to_be_focused()
                    open_search("Create a task")
                    expect(dialog.get_by_role("status").filter(has_text=NO_RESULTS)).to_be_visible()
                    expect(option).to_have_count(0)
                    expect(denial).to_have_count(0)
                    key("Escape")
                    expect(opener).to_be_focused()
                    results.append({"case": f"{method}-reset-and-viewer-filter", "status": "PASS"})
                    if method == "keyboard":
                        records["capabilities"] = fixture_editor
                        # Restore fixture authority only after closing the dialog.
                        page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")

                key("Return")
                nav = page.get_by_role("dialog", name="Workspace sections")
                expect(nav).to_be_visible()
                nav.get_by_role("link", name="All workspaces").click()
                expect(page).to_have_url(BASE + "/")
                page.get_by_role("link", name=names[SECOND], exact=False).first.click()
                expect(page).to_have_url(workspace_b)
                expect(page.get_by_role("heading", name="Work in focus")).to_be_visible()
                key("Control_L+k")
                expect(search).to_be_focused()
                search.fill("Create a task")
                expect(option).to_have_count(0)
                expect(dialog.get_by_role("status").filter(has_text=NO_RESULTS)).to_be_visible()
                expect(denial).to_have_count(0)
                assert any(row["workspace"] == "secondary" for row in authority_reads)
                results.append({"case": "workspace-switch-no-stale-alert", "status": "PASS"})
                captures.append(capture(page, "second-workspace"))
                assert orca.poll() is None
                assert not rejected and not unexpected and not errors, (rejected, unexpected, errors)
    except Exception as error:
        failure = {"type": type(error).__name__, "detail": str(error).splitlines()[0][:240]}
    finally:
        if orca.poll() is None:
            orca.terminate()
            try:
                orca.wait(timeout=6)
            except subprocess.TimeoutExpired:
                orca.kill()
                orca.wait(timeout=6)

    speech_receipts = []
    for method, query_start, selection_start, selection_end in speech_windows:
        query = utterances(query_start, selection_start)
        selection = utterances(selection_start, selection_end)
        speech_receipts.append({"activation": method,
            "result_count": sum(bool(re.search(r"\b1 result\.", msg, re.I)) for msg in query),
            "denial": sum(DENIAL.casefold() in msg.casefold() for msg in selection),
            "empty_results": sum(NO_RESULTS.casefold() in msg.casefold() for msg in selection)})
    speech_ok = len(speech_receipts) == 2 and all(
        r["denial"] > 0 and r["result_count"] > 0 for r in speech_receipts)
    result = {"theme": THEME, "runtime": runtime,
              "orca": subprocess.check_output(["orca", "--version"], text=True).strip(),
              "native_keyboard": True, "human_participants": 0, "observed_milliseconds": round((time.monotonic()-started)*1000),
              "checks": results, "screenshots": captures, "speech": speech_receipts,
              "authority_reads": authority_reads, "rejected_requests": rejected,
              "unexpected_read_count": len(unexpected) if "unexpected" in locals() else None,
              "status": "FAIL" if failure else "PASS" if speech_ok else "PARTIAL", "failure": failure}
    (OUT / "command-orca.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    sys.exit(run())
