"""Recheck the 28 draft-refresh profiles against the disposable Local API."""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import sys
from urllib.request import build_opener, ProxyHandler

from playwright.sync_api import expect, sync_playwright

retained = runpy.run_path("docs/acceptance/design-next/cca3945/fixtures/mounted_composer.py")
observer, snapshot, native_zoom = (retained[key] for key in ("observer","snapshot","native_zoom"))
PNG = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a7bUAAAAASUVORK5CYII=")
DRAFT = "Keep the unsent workshop draft\nSYNTHETIC-ORDER"
BASE = "http://127.0.0.1:5204"
SOURCE = "0b4333715cc234333c60bad79b79b5a2456aa718"
expect.set_options(timeout=int(os.environ.get("P07_ASSERT_TIMEOUT", "8000")))
SELECTION = [5, 37, "backward"]
CSS_PROFILES = ((390,440),(320,440),(844,390),(390,360),(390,225),(1366,768))


def read(path):
    with build_opener(ProxyHandler({})).open(BASE+path,timeout=8) as response:
        return json.load(response)


def attachment(page, name="order.png"):
    page.locator(".assistant-composer input[type=file]").set_input_files(
        {"name":name,"mimeType":"image/png","buffer":PNG})
    expect(page.get_by_role("button",name=f"Remove {name}")).to_be_visible()


def attachment_bytes(page):
    image = page.locator(".assistant-composer .conversation-attachment-preview")
    expect(image).to_have_count(1)
    page.wait_for_function(
        "() => document.querySelector('.assistant-composer .conversation-attachment-preview')?.naturalWidth > 0")
    src=image.get_attribute("src")
    assert src.startswith("data:image/png;base64,")
    return sha256(b64decode(src.split(",",1)[1])).hexdigest()


def active_form(page, form):
    expect(form).to_have_count(1)
    page.wait_for_function("""() => {
        const node = document.querySelector('.assistant-composer');
        return node && window.__p07Observation(node).registrations === 1;
    }""")
    return form.element_handle()


def reach_by_tab(page, target):
    for _ in range(60):
        if target.evaluate("node => node === document.activeElement"):
            return
        page.keyboard.press("Tab")
    raise AssertionError("Save request did not receive focus through Tab")


def settled(page, row, stage):
    found=snapshot(page)
    row["geometry"][stage]=found
    return found


def normal_back(page, route, wid, field, checksum):
    page.evaluate("window.__p07document = true")
    trigger=page.get_by_role("button",name="Open workspace navigation")
    if trigger.is_visible():
        trigger.click()
    page.get_by_role("link",name="Home",exact=True).filter(visible=True).last.click()
    expect(page).to_have_url(f"{BASE}/workspaces/{wid}/overview")
    page.go_back()
    expect(page).to_have_url(route)
    assert page.evaluate("window.__p07document === true")
    expect(field).to_have_value(DRAFT)
    assert attachment_bytes(page)==checksum


def selection(field):
    return field.evaluate("node => [node.selectionStart,node.selectionEnd,node.selectionDirection]")


def verify_other_focus(page, field, form, scope, checksum):
    control = page.locator('summary[aria-label="Appearance"]').filter(visible=True).first
    pattern = f"**/workspaces/{scope}/capabilities"
    held = []

    def delay(route):
        held.append((route, route.fetch()))

    field.focus()
    field.evaluate("(node, selection) => node.setSelectionRange(...selection)", SELECTION)
    old = form.element_handle()
    page.route(pattern, delay)
    try:
        page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
        page.wait_for_function("(node) => !node.isConnected", arg=old)
        for _ in range(50):
            if held:
                break
            page.wait_for_timeout(40)
        assert len(held) == 1, "Expected exactly one held capability response"
        control.focus()
        expect(control).to_be_focused()
        route, response = held[0]
        assert response.ok
        route.fulfill(response=response)
        active_form(page, form)
        expect(field).to_have_value(DRAFT)
        assert attachment_bytes(page) == checksum
        expect(control).to_be_focused()
    finally:
        page.unroute(pattern, delay)


def run(browser, fixture, theme, profile, repeat, out):
    scope,key=fixture["workspaces"]["primary"],fixture["threads"]["local"]["primary"][0]
    route=f"{BASE}/workspaces/{scope}/assistant/{key}"
    zoom=isinstance(profile,int)
    case=f"zoom-{profile*100}" if zoom else f"{profile[0]}x{profile[1]}"
    strict=profile in {(390,440),(320,440),(844,390),(1366,768)}
    row={"case":case,"theme":theme,"repeat":repeat,"geometry":{},"errors":[]}
    context=browser.new_context(no_viewport=True,color_scheme=theme) if zoom else browser.new_context(
        viewport={"width":390,"height":900},color_scheme=theme)
    page=context.new_page()
    page.set_default_timeout(12000)
    page.add_init_script(observer)
    blocked=[]
    observed_reads=[]

    def guard(route_call):
        req=route_call.request
        if req.url.startswith(BASE+"/") and req.method in ("GET","HEAD"):
            route_call.continue_()
        else:
            blocked.append(req.method)
            route_call.abort()

    def record(response):
        if response.url.endswith(("/capabilities","/api/auth/session")):
            observed_reads.append(("capabilities" if response.url.endswith("/capabilities") else "session",
                                   response.status))

    page.route("**/*",guard)
    page.on("response",record)
    try:
        row["stage"]="initial_navigation"
        page.goto(route,wait_until="domcontentloaded")
        field=page.get_by_role("textbox",name="Message the Assistant")
        form=page.locator(".assistant-composer")
        send=page.get_by_role("button",name="Save request",exact=True)
        expect(field).to_be_editable()
        row["stage"]="reload_existing_thread"
        page.reload(wait_until="domcontentloaded")
        old=active_form(page,form)
        field.fill(DRAFT)
        if zoom:
            native_zoom(page,profile)
        else:
            page.set_viewport_size({"width":profile[0],"height":profile[1]})
        row["stage"]="attachment"
        before=settled(page,row,"before_insert")
        attachment(page)
        attached=settled(page,row,"after_insert")
        expect(field).to_have_value(DRAFT)
        assert attached["textareaVisible"] and attached["textareaFocused"], "Focused editor clipped on insertion"
        assert attached["observedComposer"]["callbackCount"] > before["observedComposer"]["callbackCount"]
        if strict:
            assert attached["saveVisible"] and attached["pointerHitsSave"], "First attachment obscures Save"
        expected=sha256(PNG).hexdigest()
        assert attachment_bytes(page)==expected
        row["before_refresh_png_sha256"]=expected
        row["stage"]="permission_refresh"
        expect(field).to_be_focused()
        field.evaluate("(node, selection) => node.setSelectionRange(...selection)", SELECTION)
        assert selection(field) == SELECTION
        reads_before=len(observed_reads)
        page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
        page.wait_for_function("(node) => !node.isConnected",arg=old)
        row["detached"]=old.evaluate("node => window.__p07Observation(node)")
        assert row["detached"]["registrations"]==0 and not row["detached"]["connected"]
        active_form(page,form)
        expect(field).to_be_editable()
        expect(field).to_have_value(DRAFT)
        assert attachment_bytes(page)==expected
        restored=settled(page,row,"after_refresh")
        assert restored["observedComposer"]["registrations"]==1
        row["selection_after_refresh"] = selection(field)
        row["selection_preserved"] = row["selection_after_refresh"] == SELECTION
        row["visible_save_before_keyboard_after_refresh"] = restored["saveVisible"] and restored["pointerHitsSave"]
        if not (row["selection_preserved"] and restored["textareaFocused"] and restored["textareaVisible"]):
            row["errors"].append("Restored editor did not retain visible focus and exact selection")
        if not row["visible_save_before_keyboard_after_refresh"]:
            row["errors"].append("Save request had no immediate center hit after decoded attachment")
        row["after_refresh_png_sha256"]=expected
        row["refresh_reads"]=observed_reads[reads_before:]
        assert ("capabilities",200) in row["refresh_reads"] and ("session",200) in row["refresh_reads"]
        row["exact_draft_after_refresh"]=True
        if case in {"390x440","320x440","844x390","zoom-200","zoom-400"} and repeat<2:
            picture=out/f"{case}-{theme}-restored.png"
            page.screenshot(path=picture,animations="disabled")
            row["screenshot"]=picture.name
            row["screenshot_sha256"]=sha256(picture.read_bytes()).hexdigest()
        row["stage"]="keyboard_and_remove"
        reach_by_tab(page,send)
        keyboard=settled(page,row,"keyboard_save")
        assert keyboard["saveFocused"] and keyboard["saveVisible"] and keyboard["pointerHitsSave"]
        listbox=page.locator(".conversation-transcript")
        row["transcript"]=listbox.evaluate("""node => {
            const start=node.scrollTop;
            node.scrollTop=start===0 ? node.scrollHeight : 0;
            const moved=node.scrollTop;
            node.scrollTop=start;
            return {start,moved,clientHeight:node.clientHeight,height:node.scrollHeight};
        }""")
        assert row["transcript"]["start"]!=row["transcript"]["moved"], "Seeded transcript did not scroll"
        remove=page.get_by_role("button",name="Remove order.png")
        remove.click()
        expect(remove).to_have_count(0)
        removed=settled(page,row,"after_remove")
        assert removed["observedComposer"]["callbackCount"] > keyboard["observedComposer"]["callbackCount"]
        attachment(page)
        reattached=settled(page,row,"after_reattach")
        assert reattached["observedComposer"]["callbackCount"] > removed["observedComposer"]["callbackCount"]
        assert attachment_bytes(page)==expected
        expect(field).to_have_value(DRAFT)
        if strict:
            assert reattached["saveVisible"] and reattached["pointerHitsSave"], "Reattached PNG obscures Save"
        row["stage"]="back_roundtrip"
        if case in {"390x440","1366x768"}:
            normal_back(page,route,scope,field,expected)
            row["home_back_preserved"]=True
        row["stage"]="refresh_with_focus_moved"
        verify_other_focus(page, field, form, scope, expected)
        row["focus_moved_preserved"] = True
        assert not blocked
        row["mutation_requests"]=len(blocked)
        row["status"]="FAIL" if row["errors"] else "PASS"
        row["stage"]="complete"
    except Exception as error:
        row["errors"].append(f"{type(error).__name__}: {(str(error).splitlines() or ["assertion failed"])[0]}")
        row["mutation_requests"]=len(blocked)
        row["status"]="FAIL"
        try:
            picture = out / f"{case}-{theme}-failure.png"
            page.screenshot(path=picture, timeout=3000, animations="disabled")
            row["failure_screenshot"] = picture.name
        except Exception:
            pass
    finally:
        context.close()
    return row


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--theme",choices=("light","dark"),required=True)
    parser.add_argument("--repeat",type=int,default=1)
    parser.add_argument("--native-zoom",action="store_true")
    parser.add_argument("--only",choices=[f"{w}x{h}" for w,h in CSS_PROFILES]+["zoom-200","zoom-400"])
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    assert read("/__p07_build")["source_commit"]==SOURCE
    fixture=json.loads(args.fixture.read_text())
    assert fixture["tokens"]=={}
    results=[]
    profiles=(2,4) if args.native_zoom else CSS_PROFILES
    if args.only:
        profiles=tuple(p for p in profiles if (f"zoom-{p*100}" if isinstance(p,int) else f"{p[0]}x{p[1]}")==args.only)
    with sync_playwright() as pw:
        for profile in profiles:
            with pw.chromium.launch(headless=not args.native_zoom,executable_path="/usr/bin/google-chrome",
                    chromium_sandbox=True,args=["--window-size=1280,900","--window-position=0,0",
                    "--disable-background-networking","--no-proxy-server",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]) as browser:
                results.append(run(browser,fixture,args.theme,profile,args.repeat,args.output))
                (args.output/"matrix.json").write_text(json.dumps(results,indent=2)+"\n")
    print(json.dumps({status:sum(r["status"]==status for r in results) for status in ("PASS","FAIL")}))
    sys.exit(int(any(row["status"]=="FAIL" for row in results)))
