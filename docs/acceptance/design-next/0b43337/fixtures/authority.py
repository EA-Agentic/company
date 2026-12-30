"""Verify draft authority against a disposable OIDC SQLite API and controlled transport faults."""
import argparse
from base64 import b64encode
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import re
import sqlite3
import subprocess
import sys
import time

from playwright.sync_api import expect, sync_playwright

matrix=runpy.run_path(str(Path(__file__).with_name("real_matrix.py")))
PNG=matrix["PNG"]
BASE="https://127.0.0.1:5205"
TEXT="Private workshop text\nSYNTHETIC-ORDER"
COOKIE="__Host-agentic_company_session"
expect.set_options(timeout=int(os.environ.get("P07_ASSERT_TIMEOUT", "8000")))
PRIOR_TITLE="Private workshop for editor"
PRIOR_NOTE="Private saved note for editor 24."
COMMAND="Find a page or action"


def fence(page, selector, action):
    with page.expect_response(selector) as wait:
        action()
    return wait.value


def refresh(page):
    page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")


class Actor:
    def __init__(self, context, fixture, scratch, name="editor"):
        self.context=context
        self.fixture=fixture
        self.scratch=scratch
        self.wid=fixture["workspaces"]["primary"]
        self.writes=[]
        self.page=context.new_page()
        self.page.set_default_timeout(12000)
        self.page.route("**/*", self.guard)
        self.cookie(name)
        self.field=self.page.get_by_role("textbox",name="Message the Assistant")
        self.form=self.page.locator(".assistant-composer")

    def guard(self, route):
        req=route.request
        if req.url.startswith(BASE+"/") and req.method in {"GET","HEAD"}:
            route.continue_()
        else:
            self.writes.append(req.method)
            route.abort()

    def cookie(self,name):
        self.context.add_cookies([{"name":COOKIE,"value":self.fixture["tokens"][name],
                                   "url":BASE+"/","secure":True,"httpOnly":True}])

    def open(self, name="editor", scope="primary", index=0):
        self.page.goto(self.path(name,scope,index),wait_until="domcontentloaded")

    def path(self,name,scope,index=0):
        return f'{BASE}/workspaces/{self.fixture["workspaces"][scope]}/assistant/{self.fixture["threads"][name][scope][index]}'

    def draft(self, image=True):
        expect(self.field).to_be_editable()
        self.field.fill(TEXT)
        if image:
            self.form.locator("input[type=file]").set_input_files({"name":"private.png","mimeType":"image/png","buffer":PNG})
            expect(self.page.get_by_role("button",name="Remove private.png")).to_be_visible()

    def attached(self):
        image=self.form.locator(".conversation-attachment-preview")
        expect(image).to_have_count(1)
        self.page.wait_for_function(
            "() => document.querySelector('.assistant-composer .conversation-attachment-preview')?.naturalWidth>0")
        assert image.get_attribute("src") == "data:image/png;base64,"+b64encode(PNG).decode()

    def absent(self):
        expect(self.form).to_have_count(0)
        expect(self.page.get_by_text(TEXT,exact=True)).to_have_count(0)
        expect(self.page.get_by_role("button",name="Remove private.png")).to_have_count(0)

    def empty(self):
        expect(self.field).to_have_value("")
        expect(self.page.get_by_role("button",name="Remove private.png")).to_have_count(0)

    def sql(self, stmt, values):
        with sqlite3.connect(self.scratch/"preview.sqlite3",timeout=8) as db:
            db.execute(stmt,values)

    def role(self, value):
        self.sql("UPDATE security_workspace_members SET role=? WHERE workspace_id=? AND principal_id=?",
                 (value,self.wid,self.fixture["people"]["editor"]))

    def capabilities(self, action):
        return fence(self.page,f"**/workspaces/{self.wid}/capabilities",action)


def secured_same_editor(a):
    a.open()
    a.draft()
    old=a.form.element_handle()
    session=fence(a.page,"**/api/auth/session",lambda:refresh(a.page))
    assert session.ok and session.json()["authenticated"] is True
    a.page.wait_for_function("(node)=>!node.isConnected",arg=old)
    expect(a.field).to_have_value(TEXT)
    a.attached()
    return {"text_and_exact_png_retained":True,"mode":"signed-in fixture editor"}


def viewer_roundtrip(a):
    a.open()
    a.draft()
    try:
        a.role("viewer")
        view=a.capabilities(lambda:refresh(a.page))
        assert view.ok and view.json()["role"]=="viewer"
        a.absent()
    finally:
        a.role("editor")
    restore=a.capabilities(lambda:refresh(a.page))
    assert restore.ok and restore.json()["edit"] is True
    a.empty()
    return {"viewer_hidden":True,"prior_draft_cleared_on_restore":True}


def expired_session(a):
    a.open()
    a.draft()
    a.cookie("expired")
    reply=a.capabilities(lambda:refresh(a.page))
    assert reply.status==401
    expect(a.page.get_by_role("heading",name="Sign in again to continue")).to_be_visible()
    no_previous_private(a, command_absent=False)
    a.cookie("editor")
    a.page.get_by_role("button",name="I signed in — check session").click()
    expect(a.page.get_by_role("heading",name="Sign in again to continue")).to_have_count(0)
    a.empty()
    return {"server_status":401,"resumed_without_prior_draft":True}


def no_previous_private(a, command_absent=True):
    a.absent()
    assert a.page.locator(".conversation-transcript").count() == 0
    assert a.page.locator(".conversation-attachment-preview").count() == 0
    dom = a.page.locator("body").text_content() or ""
    if command_absent:
        expect(a.page.locator("dialog#workspace-command-dialog")).to_have_count(0)
    nodes = a.context.new_cdp_session(a.page).send("Accessibility.getFullAXTree")["nodes"]
    spoken = " ".join(
        str(node.get(prop, {}).get("value", ""))
        for node in nodes if not node["ignored"] for prop in ("name", "value", "description")
    )
    for marker in (PRIOR_TITLE, PRIOR_NOTE, "Private workshop text", "private.png"):
        assert marker not in dom, f"Previous identity marker in DOM: {marker}"
        assert marker not in spoken, f"Previous identity marker in AX tree: {marker}"


def previous_read(a):
    path = a.path("editor","primary").replace("/workspaces/","/api/workspaces/").replace("/assistant/","/conversations/")
    response = a.context.request.get(path,ignore_https_errors=True)
    assert response.status == 404
    return response.status


def switch_identity(a, *, with_draft, new_viewer=False):
    a.open()
    expect(a.page.get_by_text(PRIOR_NOTE,exact=True)).to_be_visible()
    if with_draft:
        a.draft()
    history = a.page.get_by_role("button", name="History", exact=True)
    history.press("Enter")
    expect(a.page.get_by_role("button", name=PRIOR_TITLE, exact=False).filter(visible=True).first).to_be_visible()
    a.page.get_by_role("button", name=COMMAND, exact=True).filter(visible=True).first.press("Enter")
    expect(a.page.get_by_role("dialog", name=COMMAND)).to_be_visible()
    if new_viewer:
        a.sql("UPDATE security_workspace_members SET role='viewer' WHERE workspace_id=? AND principal_id=?",
              (a.wid,a.fixture["people"]["other"]))
    try:
        a.cookie("other")
        result=fence(a.page,"**/api/auth/session",lambda:refresh(a.page))
        assert result.ok and result.json()["identity_id"]==a.fixture["people"]["other"]
        expect(a.page.get_by_text("Session changed. Reload the workspace to continue.",exact=True)).to_be_visible()
        no_previous_private(a)
        a.page.screenshot(path=OUTPUT.parent / f"identity-hidden-{THEME}-{with_draft}-{new_viewer}.png", animations="disabled")
        result=fence(a.page,"**/api/auth/session",lambda:a.page.get_by_role("button",name="Retry access").press("Enter"))
        assert result.ok and result.json()["identity_id"]==a.fixture["people"]["other"]
        expect(a.page.get_by_text("Session changed. Reload the workspace to continue.",exact=True)).to_be_visible()
        no_previous_private(a)
        denied=previous_read(a)
        a.page.reload(wait_until="domcontentloaded")
        expect(a.page.get_by_text("Session changed. Reload the workspace to continue.",exact=True)).to_have_count(0)
        expect(a.page.get_by_text(PRIOR_TITLE,exact=True)).to_have_count(0)
        expect(a.page.get_by_text(PRIOR_NOTE,exact=True)).to_have_count(0)
        a.open("other")
        expect(a.page.get_by_text("Private saved note for other 24.",exact=True)).to_be_visible()
        expect(a.page.get_by_text(PRIOR_TITLE,exact=True)).to_have_count(0)
        if new_viewer:
            a.absent()
        else:
            a.empty()
    finally:
        if new_viewer:
            a.sql("UPDATE security_workspace_members SET role='editor' WHERE workspace_id=? AND principal_id=?",
                  (a.wid,a.fixture["people"]["other"]))
    return {"old_private_thread_denied":denied,"previous_dom_and_ax_empty":True,
            "prior_command_dialog_unmounted":True,"explicit_reload_loaded_new_identity_only":True,
            "with_draft":with_draft,"new_role":"viewer" if new_viewer else "editor"}


def identity_replaced(a):
    return switch_identity(a, with_draft=True)


def identity_replaced_without_draft(a):
    return switch_identity(a, with_draft=False)


def identity_replaced_by_viewer(a):
    return switch_identity(a, with_draft=True, new_viewer=True)


def replaced_identity_late_session(a):
    a.open()
    a.draft()
    expect(a.page.get_by_text(PRIOR_NOTE,exact=True)).to_be_visible()
    pattern = "**/api/auth/session"
    held = []

    def delay(route):
        if held:
            route.fallback()
            return
        response = a.context.request.get(route.request.url, ignore_https_errors=True)
        assert response.ok and response.json()["identity_id"] == a.fixture["people"]["editor"]
        held.append((route,response))

    a.page.route(pattern,delay)
    try:
        refresh(a.page)
        for _ in range(50):
            if held:
                break
            a.page.wait_for_timeout(40)
        assert len(held) == 1
        no_previous_private(a, command_absent=False)
        a.cookie("other")
        new=fence(a.page,pattern,lambda:refresh(a.page))
        assert new.ok and new.json()["identity_id"] == a.fixture["people"]["other"]
        expect(a.page.get_by_text("Session changed. Reload the workspace to continue.",exact=True)).to_be_visible()
        route, response = held[0]
        route.fulfill(response=response)
        a.page.wait_for_timeout(500)
        expect(a.page.get_by_text("Session changed. Reload the workspace to continue.",exact=True)).to_be_visible()
        no_previous_private(a)
        denied=previous_read(a)
    finally:
        a.page.unroute(pattern,delay)
    return {"late_session_old_private_thread_denied":denied,"previous_dom_and_ax_empty":True}


def thread_workspace_archive(a):
    a.open()
    a.draft()
    second=a.page.get_by_role("button",name=re.compile(r"^Workshop primary thread 2"))
    if not second.is_visible():
        a.page.get_by_role("button",name="History",exact=True).click()
    second.click()
    expect(a.page).to_have_url(a.path("editor","primary",1))
    a.empty()
    a.page.go_back()
    expect(a.page).to_have_url(a.path("editor","primary",0))
    expect(a.field).to_have_value(TEXT)
    a.attached()
    a.page.get_by_role("button",name="Switch workspace, current:",exact=False).filter(visible=True).first.click()
    a.page.get_by_role("searchbox",name="Find a workspace").fill("P07 Second Workshop")
    a.page.get_by_role("link",name="P07 Second Workshop",exact=True).click()
    expect(a.page).to_have_url(f'{BASE}/workspaces/{a.fixture["workspaces"]["secondary"]}/overview')
    a.page.get_by_role("link",name="Assistant",exact=True).filter(visible=True).first.click()
    a.empty()
    a.open("editor","archived")
    expect(a.page.get_by_text("Archived workspace. Existing work remains available for review.",exact=True)).to_be_visible()
    a.absent()
    a.open()
    a.empty()
    return {"thread_isolation":True,"back_preserved_exact_png":True,"workspace_isolation":True,"archived_editor_absent":True}


def unavailable_retry(a):
    a.open()
    a.draft()
    pattern="**/api/auth/session"
    def unavailable(route):
        route.fulfill(status=503,json={"detail":"Synthetic session endpoint outage"})
    a.page.route(pattern,unavailable)
    try:
        one=fence(a.page,pattern,lambda:refresh(a.page))
        assert one.status==503
        expect(a.page.get_by_role("button",name="Retry access")).to_be_visible()
        a.absent()
    finally:
        a.page.unroute(pattern,unavailable)
    two=fence(a.page,pattern,lambda:a.page.get_by_role("button",name="Retry access").click())
    assert two.ok and two.json()["identity_id"]==a.fixture["people"]["editor"]
    a.empty()
    return {"initial_status":503,"retry_rechecked_real_session":True,"failed_draft_discarded":True}


def unavailable_changed_retry(a):
    a.open()
    a.draft()
    pattern="**/api/auth/session"
    def unavailable(route):
        route.fulfill(status=503,json={"detail":"Synthetic session endpoint outage"})
    a.page.route(pattern,unavailable)
    try:
        assert fence(a.page,pattern,lambda:refresh(a.page)).status==503
        expect(a.page.get_by_role("button",name="Retry access")).to_be_visible()
        a.absent()
    finally:
        a.page.unroute(pattern,unavailable)
    a.cookie("other")
    available=fence(a.page,pattern,lambda:a.page.get_by_role("button",name="Retry access").click())
    assert available.ok and available.json()["identity_id"]==a.fixture["people"]["other"]
    expect(a.page.get_by_text("Session changed. Reload the workspace to continue.",exact=True)).to_be_visible()
    no_previous_private(a)
    return {"initial_status":503,"retry_checked_replaced_identity":True,"editor_stayed_hidden":True}


def capability_denied(a):
    a.open()
    a.draft()
    person=a.fixture["people"]["editor"]
    try:
        a.sql("DELETE FROM security_workspace_members WHERE workspace_id=? AND principal_id=?",(a.wid,person))
        reply=a.capabilities(lambda:refresh(a.page))
        assert reply.status==403
        no_previous_private(a, command_absent=False)
    finally:
        a.sql("INSERT OR REPLACE INTO security_workspace_members (workspace_id,principal_id,subject,role) VALUES (?,?,?,?)",
              (a.wid,person,"p07-editor","editor"))
    expect(a.page.get_by_role("button",name="Retry access")).to_be_visible()
    a.page.get_by_role("button",name="Retry access").click()
    a.empty()
    return {"server_status":403,"restored_authority_empty":True}


def late_refresh(a):
    a.open()
    a.draft()
    held=[]
    pattern=f"**/workspaces/{a.wid}/capabilities"
    def delay(route):
        if held:
            route.fallback()
        else:
            received=a.context.request.get(route.request.url,ignore_https_errors=True)
            assert received.ok and received.json()["edit"] is True
            held.append((route,received))
    a.page.route(pattern,delay)
    try:
        refresh(a.page)
        for _ in range(50):
            if held:
                break
            a.page.wait_for_timeout(40)
        assert len(held)==1
        a.absent()
        a.role("viewer")
        later=a.capabilities(lambda:refresh(a.page))
        assert later.ok and later.json()["role"]=="viewer"
        expect(a.page.get_by_text("viewer access",exact=True)).to_be_visible()
        route,received=held[0]
        route.fulfill(response=received)
        a.page.wait_for_timeout(500)
        expect(a.page.get_by_text("viewer access",exact=True)).to_be_visible()
        a.absent()
    finally:
        a.page.unroute(pattern,delay)
        a.role("editor")
    a.capabilities(lambda:refresh(a.page))
    a.empty()
    return {"old_edit_response_delivered_after_viewer":True,"old_response_did_not_restore_editor":True}


def managed_viewer(a):
    a.cookie("managed")
    a.open("managed")
    role=a.context.request.get(f"{BASE}/api/workspaces/{a.wid}/capabilities",ignore_https_errors=True)
    assert role.ok and role.json()["role_source"]=="managed" and role.json()["role"]=="viewer"
    expect(a.page.get_by_text("Directory-managed",exact=False)).to_be_visible()
    a.absent()
    who=a.fixture["people"]["managed"]
    try:
        a.sql("UPDATE identity_managed_memberships SET expires_at=?,observed_at=? WHERE workspace_id=? AND principal_id=?",
              (int(time.time())-5,int(time.time())-20,a.wid,who))
        denied=a.capabilities(lambda:refresh(a.page))
        assert denied.status==403
        a.absent()
    finally:
        a.sql("UPDATE identity_managed_memberships SET expires_at=?,observed_at=? WHERE workspace_id=? AND principal_id=?",
              (int(time.time())+3600,int(time.time()),a.wid,who))
    return {"directory_lease_read_only":True,"expired_lease_denied":403}


def pending_save(a):
    a.open()
    a.draft(image=False)
    posted=[]
    pattern="**/assistant/requests"
    def unknown(route):
        assert route.request.method=="POST"
        posted.append("attempt")
        route.fulfill(status=503,json={"detail":"Synthetic save receipt unavailable"})
    a.page.route(pattern,unknown)
    try:
        a.page.get_by_role("button",name="Save request",exact=True).click()
        expect(a.page.get_by_text("No automatic retry was made",exact=False)).to_be_visible()
        assert len(posted)==1
        auth=fence(a.page,"**/api/auth/session",lambda:refresh(a.page))
        assert auth.ok
        expect(a.field).to_have_value(TEXT)
        expect(a.page.get_by_role("button",name="Retry request",exact=True)).to_be_visible()
        a.page.wait_for_timeout(600)
        assert len(posted)==1
    finally:
        a.page.unroute(pattern,unknown)
    return {"explicit_save_attempts":len(posted),"automatic_retries":0,"save_requests_reaching_backend":0}


CASES=(secured_same_editor,viewer_roundtrip,expired_session,identity_replaced,thread_workspace_archive,
       unavailable_retry,unavailable_changed_retry,capability_denied,late_refresh,managed_viewer,pending_save)
EXTENDED=(identity_replaced_without_draft,identity_replaced_by_viewer,replaced_identity_late_session)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch",type=Path,required=True)
    parser.add_argument("--theme",choices=("light","dark"),required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--only",choices=[case.__name__ for case in CASES+EXTENDED],nargs="+")
    parser.add_argument("--extended", action="store_true")
    args=parser.parse_args()
    OUTPUT, THEME = args.output, args.theme
    args.output.parent.mkdir(parents=True,exist_ok=True)
    assert args.scratch.parent.name.startswith("ac-0b43337.") and args.scratch.name=="oidc"
    fixture=json.loads((args.scratch/"fixture-private.json").read_text())
    pubkey=subprocess.check_output(["openssl","x509","-in",str(args.scratch/"tls.crt"),"-noout","-pubkey"])
    der=subprocess.check_output(["openssl","pkey","-pubin","-outform","DER"],input=pubkey)
    pin=b64encode(sha256(der).digest()).decode()
    results=[]
    with sync_playwright() as pw, pw.chromium.launch(executable_path="/usr/bin/google-chrome",
            chromium_sandbox=True,args=["--no-proxy-server","--disable-background-networking",
                 "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                 "--ignore-certificate-errors-spki-list="+pin]) as browser:
        cases = CASES+EXTENDED if args.extended or args.only else CASES
        for case in cases:
            if args.only and case.__name__ not in args.only:
                continue
            with browser.new_context(viewport={"width":1366,"height":768},color_scheme=args.theme,service_workers="block") as context:
                actor=Actor(context,fixture,args.scratch)
                row={"case":case.__name__,"theme":args.theme}
                try:
                    auth=context.request.get(BASE+"/api/auth/session",ignore_https_errors=True)
                    assert auth.ok and auth.json()["authenticated"], f"Seeded browser session unavailable ({auth.status})"
                    row.update(case(actor))
                    assert not actor.writes
                    row["status"]="PASS"
                except Exception as error:
                    row.update(status="FAIL",error=f"{type(error).__name__}: {(str(error).splitlines() or ["assertion failed"])[0]}")
                    try:
                        picture=OUTPUT.parent/f"{case.__name__}-{THEME}-failure.png"
                        actor.page.screenshot(path=picture,timeout=3000,animations="disabled")
                        row["screenshot"]=picture.name
                    except Exception:
                        pass
                row["unexpected_mutations"]=len(actor.writes)
                results.append(row)
                args.output.write_text(json.dumps(results,indent=2)+"\n")
    print(json.dumps(results))
    sys.exit(int(any(row["status"]=="FAIL" for row in results)))
