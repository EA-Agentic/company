"""Exercise conversation-first Assistant and durable action links in a browser."""
import argparse
import json
from pathlib import Path
from datetime import datetime, timedelta, timezone
from base64 import b64decode
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from smoke_task_assistant_browser import AGENT, CHAT, MESSAGE, TASK, TURN


WORKSPACE = "12345678-1234-4123-8123-123456789abc"
SPECIALIST = "66666666-6666-4666-8666-666666666666"
CONSULT = "77777777-7777-4777-8777-777777777777"
CONSULT_TURN = "88888888-8888-4888-8888-888888888888"
PROFILE = "99999999-9999-4999-8999-999999999999"
FOLLOWUP = "11111111-1111-4111-8111-111111111111"
FOLLOWUP_TURN = "22222222-2222-4222-8222-222222222222"
STAMP = "2026-11-22T00:00:00Z"
PROMPT = "Create a checkout task and consult a specialist."
PNG = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a7bUAAAAASUVORK5CYII=")


def run(base_url, chrome, evidence_dir=None):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path=chrome)
        for width, theme in ((1360, "light"), (390, "light"), (390, "dark")):
            page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=theme)
            page.set_default_timeout(10000)
            root = f"/api/workspaces/{WORKSPACE}"
            conversation = dict(id=CHAT, workspace_id=WORKSPACE, title=PROMPT,
                agent_id=AGENT, created_at=STAMP, visibility="private", assistant_mode=True)
            message = dict(id=MESSAGE, conversation_id=CHAT, sequence=1, role="user", content=PROMPT, created_at=STAMP)
            turn = dict(id=TURN, conversation_id=CHAT, message_id=MESSAGE, state="blocked", run_id=None,
                blocked_reason="MODEL_EXECUTION_UNAVAILABLE", response_available=False, response_text=None,
                grounding_state=None, response_evidence=[], created_at=STAMP)
            messages, turns = [message], [turn]
            consulted = {**turn, "id": CONSULT_TURN, "conversation_id": CONSULT}
            specialist = dict(id=SPECIALIST, name="Checkout specialist", role="Store verification",
                              enabled=True, capabilities=["Review"], skills=[])
            actions = [
                dict(kind="create_task", title="Verify checkout", expected_result="Record the checkout outcome", index=0),
                dict(kind="create_agent", name="Store analyst", role="Audit checkout", index=1),
                dict(kind="consult_agent", agent_id=SPECIALIST, question="What should we verify?", index=2),
            ]
            for index, item in enumerate(actions):
                item.update(proposal_hash=("%x" % (index+1))*64, target_id=None, consultation=None,
                            agent=specialist if index==2 else None)
            identity = "assistant-fixture"
            editor = True
            writes, rows, errors, repairs = [], [], [], []
            attempts = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            action_path = f"/assistant/turns/{TURN}/actions"
            turn_path = f"/conversations/{CHAT}/turns/{TURN}/start"
            specialist_path = f"/conversations/{CONSULT}/turns/{CONSULT_TURN}/start"

            def fixture(route):
                request = route.request
                parsed = urlsplit(request.url)
                path = parsed.path.removeprefix(root)
                if request.method == "GET":
                    if path == "/api/auth/session":
                        return route.fulfill(json={"mode":"local","authenticated":True,"platform_admin":True,
                                                   "identity_id":identity,"display_name":"Private operator A" if identity=="assistant-fixture" else "Operator B"})
                    if path == "/api/workspaces":
                        return route.fulfill(json=[{"id":WORKSPACE,"name":"Fixture workspace","blueprint_id":"company",
                                                    "description":"","created_at":STAMP}])
                    if path in ("/api/blueprints", "/missions", "/organization/teams", "/organization/relations"):
                        return route.fulfill(json=[])
                    if path == "/capabilities":
                        if identity == "denied-account":
                            return route.fulfill(status=403, json={"detail":"Workspace denied"})
                        if not editor:
                            return route.fulfill(json={"mode":"local","role":"viewer","edit":False,
                                                       "review":False,"manage":False,"operations":[]})
                        return route.fulfill(json={"mode":"local","role":"operator","edit":True,"review":True,"manage":True,
                            "operations":[{"method":"POST","route":root+key} for key in
                                ("/assistant/requests","/artifacts",action_path+"/{index}","/conversations/{cid}/turns/{tid}/start")]})
                    if path == "/action-readiness":
                        # This fixture exercises an operator with a separately confirmed quote.
                        query = parse_qs(parsed.query)
                        now = datetime.now(timezone.utc)
                        return route.fulfill(json={"schema_version": 1, "action": query["action"][0],
                            "scope": {"workspace_id": WORKSPACE, **{k: v[0] for k, v in query.items() if k != "action"}},
                            "supported": True, "authorization": "allowed", "readiness": "ready", "checks": [],
                            "observed_at": now.isoformat(), "stale_after": (now + timedelta(seconds=30)).isoformat(), "preflight_kind": None})
                    if path == "/assistant/settings":
                        return route.fulfill(json={"agent_id":None,"version":0})
                    if path == "/organization/agents":
                        return route.fulfill(json=[dict(id=AGENT,name="Coordinator",enabled=True),specialist])
                    if path == "/conversations":
                        assert parse_qs(parsed.query).get("assistant") == ["true"]
                        return route.fulfill(json={"items":rows,"next_cursor":None})
                    if path == f"/conversations/{CHAT}":
                        return route.fulfill(json=conversation)
                    if path == f"/conversations/{CHAT}/messages":
                        return route.fulfill(json={"items":messages,"next_cursor":None})
                    if path == f"/conversations/{CHAT}/turns":
                        return route.fulfill(json={"items":turns,"next_cursor":None})
                    if path == f"/assistant/conversations/{CHAT}/activity":
                        events = [{"id": MESSAGE, "kind": "message_saved", "at": STAMP,
                                   "turn_id": TURN, "mission_id": None, "detail": None, "state": None}]
                        return route.fulfill(json={"events": events, "repairs": repairs,
                                                   "latest_request": None, "history_limited": False})
                    if path.endswith("/readiness"):
                        quoted_turn = parse_qs(parsed.query).get("turn_id")
                        if quoted_turn == [FOLLOWUP_TURN]:
                            if repairs:
                                return route.fulfill(json={"ready":True,"capacity_revision":1,"price_revision":2,
                                    "max_reservation_microcredits":1000,"reservation_currency":"codex_credit",
                                    "history_state":"available","context_sha256":"b"*64,"recipient_name":"Review provider",
                                    "image_input":{"manifest_sha256":"a"*64,"image_count":1}})
                            return route.fulfill(json={"ready":True,"history_state":"unavailable",
                                                      "history_blocker":"PRIOR_TURN_UNRESOLVED"})
                        assert quoted_turn in ([TURN],[CONSULT_TURN])
                        return route.fulfill(json={"ready":True,"capacity_revision":1,"price_revision":2,
                            "max_reservation_microcredits":1000,"reservation_currency":"codex_credit",
                            "history_state":"available","context_sha256":"a"*64})
                    if path == action_path:
                        return route.fulfill(json={"items":actions})
                    return route.fulfill(json={"items":[],"total":0,"next_cursor":None})
                writes.append(path)
                body = request.post_data_json
                if path == "/assistant/requests":
                    if body.get("conversation_id"):
                        assert body["conversation_id"] == CHAT and body["repair_mission_id"] == PROFILE
                        assert body["attachments"] == [{"artifact_id":TASK,"sha256":"c"*64}]
                        attempts.append(body["request_id"])
                        if len(attempts) == 1:
                            return route.fulfill(status=503, json={"detail":"Receipt unavailable"})
                        messages[-1].update(content=body["content"], repair_mission_id=PROFILE)
                        return route.fulfill(json={"conversation":conversation,"message":messages[-1],"turn":turns[-1],
                            "repair_reference":{"id":PROFILE,"title":"Second repair","project_id":TASK,"plan_sha256":"b"*64}})
                    assert body["content"] == PROMPT and not body.get("agent_id") and not body.get("conversation_id")
                    rows.append(conversation)
                    return route.fulfill(status=201,json={"conversation":conversation,"message":message,"turn":turn})
                if path in (turn_path,specialist_path):
                    assert body["confirm_max_reservation_microcredits"] == 1000
                    assert body["expected_context_sha256"] == "a"*64
                    record = turn if path == turn_path else consulted
                    record.update(state="completed",blocked_reason="",response_available=True,
                                  response_text="Proposed workspace actions." if record is turn else "Check the final total.")
                    return route.fulfill(status=202,json=record)
                if path.startswith(action_path+"/"):
                    index=int(path.rsplit("/",1)[-1])
                    assert body == {"proposal_hash":actions[index]["proposal_hash"]}
                    actions[index]["target_id"] = [TASK,PROFILE,CONSULT][index]
                    if index==2:
                        actions[index]["consultation"] = consulted
                    return route.fulfill(status=201,json={"target_id":actions[index]["target_id"]})
                raise AssertionError(f"Unexpected write {path}")

            page.route("**/api/**", fixture)
            overview = f"{base_url}/workspaces/{WORKSPACE}"
            url = f"{overview}/assistant"
            page.goto(overview, wait_until="networkidle")
            page.locator('.overview-other-starts > summary').click()
            quick_start = page.get_by_role("navigation", name="Other ways to start")
            expect(page.get_by_role("link", name="Create a task", exact=True)).to_have_attribute("href", f"/workspaces/{WORKSPACE}/tasks/new")
            expect(quick_start.get_by_role("link", name="Plan a mission")).to_have_attribute("href", f"/workspaces/{WORKSPACE}/missions/new")
            expect(quick_start.get_by_role("link", name="Chat with an agent")).to_have_attribute("href", f"/workspaces/{WORKSPACE}/conversations/new")
            page.get_by_role("button", name="Open Assistant").click()
            expect(page).to_have_url(url)
            expect(page.get_by_label("Message the Assistant")).to_have_value("")
            page.go_back()
            draft = page.get_by_label("Ask the Assistant")
            draft.fill(PROMPT)
            page.get_by_role("button", name="Continue in Assistant").click()
            expect(page.get_by_role("heading",name="What would you like to get done?")).to_be_visible()
            composer = page.get_by_label("Message the Assistant")
            expect(composer).to_be_visible()
            expect(composer).to_have_value(PROMPT)
            assert not page.get_by_label("Conversation title").count()
            page.get_by_role("button",name="Review agents").click()
            expanded_draft = PROMPT + "\n\nWhich agents are available, and what work can they handle?"
            expect(composer).to_have_value(expanded_draft)
            page.go_back()
            expect(draft).to_have_value(expanded_draft)
            draft.fill(PROMPT)
            page.get_by_role("button", name="Continue in Assistant").click()
            expect(composer).to_have_value(PROMPT)
            assert not writes
            page.get_by_role("button",name="Save request",exact=True).click()
            expect(page).to_have_url(url + f"/{CHAT}")
            expect(page.get_by_text(PROMPT,exact=True).last).to_be_visible()
            title = page.get_by_role("heading", name=PROMPT, exact=True)
            expect(title).to_have_css("direction", "ltr")
            expect(page.get_by_role("button", name="Save request", exact=True)).to_have_count(1)
            assert writes == ["/assistant/requests"]
            page.go_back()
            expect(page).to_have_url(url)
            expect(composer).to_have_value("")
            page.go_forward()
            expect(page).to_have_url(url + f"/{CHAT}")
            expect(page.locator(".assistant-request-status")).to_contain_text("Review the model quote or setup")
            page.get_by_role("button", name="Open latest request").click()
            expect(page.locator(f"#assistant-turn-{TURN}")).to_be_focused()
            assert writes == ["/assistant/requests"]
            page.get_by_role("button",name="Confirm model request").click()
            expect(page.get_by_role("button",name="Create task",exact=True)).to_be_visible()
            expect(page.locator(".assistant-request-status")).to_have_count(0)
            page.get_by_role("button",name="View latest reply").click()
            expect(page.locator(f"#assistant-turn-{TURN} .conversation-agent-response")).to_be_focused()
            assert writes == ["/assistant/requests",turn_path]

            page.get_by_role("button",name="Create task",exact=True).click()
            expect(page.get_by_role("link",name="Open saved task")).to_have_attribute("href",f"/workspaces/{WORKSPACE}/tasks/{TASK}")
            page.get_by_role("button",name="Create disabled agent").click()
            expect(page.get_by_role("link",name="Open disabled profile")).to_be_visible()
            page.get_by_role("button",name="Prepare consultation").click()
            expect(page.get_by_role("button",name="Confirm specialist request")).to_be_visible()
            assert writes[-1] == action_path + "/2"
            page.get_by_role("button",name="Confirm specialist request").click()
            expect(page.get_by_text("Check the final total.")).to_be_visible()
            assert writes[-1] == specialist_path
            page.reload(wait_until="domcontentloaded")
            expect(page.get_by_role("link",name="Open saved task")).to_be_visible()
            expect(page.get_by_text("Check the final total.")).to_be_visible()
            assert not page.get_by_role("button",name="Create task",exact=True).count()
            composer.fill("Follow up on the work")
            if width == 390:
                page.set_viewport_size({"width":390,"height":440})
                send = page.get_by_role("button",name="Save request",exact=True)
                expect(composer).to_be_focused()
                expect(composer).to_be_in_viewport(ratio=1)
                expect(send).to_be_in_viewport(ratio=1)
                assert send.evaluate("""e => {
                    const r = e.getBoundingClientRect();
                    return e.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
                }""")
                composer.fill("Follow up on the work\nORDER-SAMPLE-SKU-1")
                page.locator('.assistant-composer input[type=file]').set_input_files({
                    "name":"order.png","mimeType":"image/png","buffer":PNG})
                expect(page.get_by_role("button",name="Remove order.png")).to_be_visible()
                expect(send).to_be_in_viewport(ratio=1)
                expect(composer).to_be_in_viewport(ratio=1)
                expect(composer).to_have_value("Follow up on the work\nORDER-SAMPLE-SKU-1")
                geometry = page.evaluate("""async () => {
                    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                    const send = document.querySelector(".assistant-send");
                    const bounds = send.getBoundingClientRect();
                    const target = document.elementFromPoint(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
                    return {
                        panelBottom: document.querySelector(".conversation-content").getBoundingClientRect().bottom,
                        sendReceivesPointer: send.contains(target), sendBounds: bounds.toJSON(),
                        elementAtCenter: target?.tagName ?? null, viewportHeight: innerHeight,
                        contentHeight: document.querySelector(".conversation-content").clientHeight,
                        transcriptHeight: document.querySelector(".conversation-transcript").clientHeight,
                    };
                }""")
                assert geometry["panelBottom"] <= geometry["viewportHeight"], geometry
                assert geometry["sendReceivesPointer"], ("Send button is obscured or offscreen", geometry)
                assert geometry["contentHeight"] <= geometry["viewportHeight"], ("Conversation exceeds viewport", geometry)
                assert geometry["transcriptHeight"] > 0, ("Transcript has collapsed", geometry)
                if evidence_dir:
                    evidence_dir.mkdir(parents=True, exist_ok=True)
                    stem = "assistant-390x440" if theme == "light" else "assistant-390x440-dark"
                    (evidence_dir / f"{stem}.json").write_text(json.dumps(geometry, indent=2) + "\n")
                    page.screenshot(path=evidence_dir / f"{stem}.png")
                page.get_by_role("button",name="Remove order.png").click()
                expect(page.get_by_role("button", name="Remove order.png")).to_have_count(0)
                page.set_viewport_size({"width":390,"height":900})
                expect(send).to_be_in_viewport(ratio=1)
                # Revalidate the same identity and require a new form on the same thread.
                page.locator('.assistant-composer input[type=file]').set_input_files({
                    "name":"retained.png","mimeType":"image/png","buffer":PNG})
                remove_retained = page.get_by_role("button", name="Remove retained.png")
                expect(remove_retained).to_be_visible()
                composer.focus()
                composer.evaluate("field => field.setSelectionRange(2, 8, 'backward')")
                page.set_viewport_size({"width":390,"height":440})
                expect(send).to_be_in_viewport(ratio=1)
                original = composer.element_handle()
                page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                page.wait_for_function("field => !field.isConnected", arg=original)
                expect(composer).to_be_editable()
                expect(composer).to_have_value("Follow up on the work\nORDER-SAMPLE-SKU-1")
                expect(remove_retained).to_be_visible()
                expect(composer).to_be_focused()
                expect(composer).to_be_in_viewport(ratio=1)
                expect(send).to_be_in_viewport(ratio=1)
                assert composer.evaluate("el => [el.selectionStart,el.selectionEnd,el.selectionDirection]") == [2,8,"backward"]
                assert send.evaluate("""async button => {
                    await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
                    const r = button.getBoundingClientRect();
                    return button.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2));
                }"""), "Save must be hittable immediately after refresh without keyboard intervention"
                assert len(writes) == 6
                remove_retained.click()
                expect(remove_retained).to_have_count(0)
                print(f"{theme}: same-editor refresh retained multiline draft and PNG without a write PASS")
                for w, h in ((390, 440), (320, 440), (844, 390)):
                    page.set_viewport_size({"width": 390, "height": 900})
                    composer.fill("Retain this draft\nwhile attaching")
                    page.set_viewport_size({"width": w, "height": h})
                    expect(send).to_be_in_viewport(ratio=1)
                    page.locator('.assistant-composer input[type=file]').set_input_files({
                        "name": "repeat.png", "mimeType": "image/png", "buffer": PNG})
                    remove = page.get_by_role("button", name="Remove repeat.png")
                    expect(remove).to_be_visible()
                    expect(send).to_be_in_viewport(ratio=1)
                    expect(composer).to_be_focused()
                    previous = composer.element_handle()
                    page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                    page.wait_for_function("field => !field.isConnected", arg=previous)
                    expect(composer).to_be_focused()
                    expect(remove).to_be_visible()
                    expect(composer).to_be_in_viewport(ratio=1)
                    assert send.evaluate("""async button => {
                        await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
                        const r = button.getBoundingClientRect();
                        return button.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2));
                    }"""), (theme, w, h)
                    expect(send).to_be_in_viewport(ratio=1)
                    expect(composer).to_be_in_viewport(ratio=1)
                    remove.click()
                    expect(remove).to_have_count(0)
                    expect(composer).to_have_value("Retain this draft\nwhile attaching")
                    print(f"Remounted Assistant {w}x{h} {theme}: attachment and draft PASS")
                page.set_viewport_size({"width":390,"height":900})
                composer.fill("Follow up on the work")
            page.locator('.assistant-composer input[type=file]').set_input_files({
                "name":"evidence.txt","mimeType":"text/plain","buffer":b"fixture evidence"})
            expect(page.locator(".assistant-composer")).to_contain_text("evidence.txt")
            page.get_by_role("link", name="Open saved task").click()
            expect(page).to_have_url(f"{overview}/tasks/{TASK}")
            page.go_back()
            expect(composer).to_have_value("Follow up on the work")
            expect(page.locator(".assistant-composer")).to_contain_text("evidence.txt")
            assert len(writes) == 6 and not errors and page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            print(f"{width}px {theme}: Overview entry, editable draft roundtrip, explicit intake, reviewed actions and receipts PASS")

            messages.append({**message, "id": FOLLOWUP, "sequence": 2, "content": "A saved follow-up"})
            turns.append({**turn, "id": FOLLOWUP_TURN, "message_id": FOLLOWUP, "state": "blocked",
                          "run_id": None, "response_available": False, "response_text": None})
            turn.update(state="unknown", run_id=PROFILE, blocked_reason="USAGE_EXCEEDS_BOUND",
                        response_available=False, response_text=None)
            page.reload(wait_until="domcontentloaded")
            expect(page.get_by_text("A saved follow-up", exact=True)).to_be_visible()
            page.get_by_role("button", name="Open latest request").click()
            expect(page.locator(f"#assistant-turn-{FOLLOWUP_TURN}")).to_be_focused()
            expect(page.get_by_text("The model reported usage above the confirmed limit. The reservation needs review.")).to_be_visible()
            expect(page.get_by_text("An earlier request is still pending", exact=False)).to_be_visible()
            expect(page.get_by_role("button", name="Confirm model request")).to_have_count(0)
            page.get_by_role("button", name="Start a new conversation").click()
            expect(page).to_have_url(url)
            expect(composer).to_have_value("")
            page.go_back(wait_until="domcontentloaded")
            expect(page.get_by_text("A saved follow-up", exact=True)).to_be_visible()
            assert len(writes) == 6 and not errors
            print(f"{width}px {theme}: unresolved earlier run explains the hold, opens a separate draft and preserves the message PASS")
            project = {"id":TASK,"name":"Scoped project"}
            progress = {"project":project,"plan_sha256":"b"*64,"checked_at":STAMP,"next_step":None,
                        "tasks":[],"issues":[],"execution_state":None,"work_reported":False,"qa":None,"can_prepare":False}
            for mid, title in ((SPECIALIST,"First repair"),(PROFILE,"Second repair")):
                repairs.append({"id":mid,"title":title,"turn_id":TURN,"state":"reviewed","progress":progress})
            page.reload(wait_until="domcontentloaded")
            work_status = page.get_by_role("button", name="Activity and work status", exact=False)
            expect(work_status).to_contain_text("Scoped project")
            work_status.click()
            dialog = page.get_by_role("dialog", name="Activity and work status")
            expect(dialog.get_by_text("Assistant response", exact=True)).to_be_visible()
            page.keyboard.press("Escape")
            expect(dialog).to_be_hidden()
            expect(work_status).to_be_focused()
            work_status.click()
            status = page.get_by_role("region", name="Request work status")
            status.get_by_text("Other missions in this conversation",exact=False).click()
            status.locator("article").filter(has_text="Second repair").get_by_role("button",name="Follow up on this mission").click()
            expect(dialog).to_be_hidden()
            expect(page.locator(".assistant-repair-target")).to_contain_text("Second repair")
            expect(composer).to_be_focused()
            composer.fill("Check this screenshot")
            page.locator('.assistant-composer input[type=file]').set_input_files({
                "name":"evidence.png","mimeType":"image/png","buffer":b"fixture image"})
            page.route("**/artifacts*", lambda r: r.fulfill(json={"id":TASK,"sha256":"c"*64}))
            page.get_by_role("button",name="Save request",exact=True).click()
            retry = page.get_by_role("button",name="Retry request")
            expect(retry).to_be_visible()
            work_status.click()
            status.get_by_role("link",name="Second repair",exact=True).click()
            page.go_back()
            expect(retry).to_be_visible()
            retry.click()
            expect(composer).to_have_value("")
            assert len(attempts)==2 and attempts[0]==attempts[1]
            for reload_page in (False,True):
                if reload_page:
                    page.reload(wait_until="domcontentloaded")
                work_status.click()
                expect(status.locator(":scope > article")).to_contain_text("Second repair")
                page.keyboard.press("Escape")
                followup = page.locator(f"#assistant-turn-{FOLLOWUP_TURN}")
                expect(followup).to_contain_text("1 attached image will be shared with Review provider.")
                expect(followup.get_by_role("checkbox")).to_have_count(0)
                expect(followup.get_by_role("button",name="Analyze and prepare repair")).to_have_count(0)
            assert not errors, errors
            print(f"{width}px {theme}: scoped evidence, selected mission, same-request retry and reloaded model quote PASS")
            if width == 390:
                before = list(writes)
                refresh = "window.dispatchEvent(new Event('agentic_company:permissions-refresh'))"
                composer.fill("Discard when editing is revoked")
                editor = False
                page.evaluate(refresh)
                expect(page.get_by_text("Editor access is required to send a request.", exact=True)).to_be_visible()
                expect(composer).to_have_count(0)
                editor = True
                page.evaluate(refresh)
                expect(composer).to_be_editable()
                expect(composer).to_have_value("")
                private_text = messages[-1]["content"]
                assert private_text == "Check this screenshot"
                transcript = page.locator(".conversation-transcript")
                expect(transcript).to_contain_text(private_text)
                composer.fill("Do not transfer between identities")
                expect(page.locator('.app-shell')).to_have_count(1)
                expect(page.get_by_text("Private operator A", exact=True).first).to_be_attached()
                identity = "different-editor"
                page.evaluate(refresh)
                expect(page.get_by_text("Session changed. Reload the workspace to continue.", exact=True)).to_be_visible()
                expect(composer).to_have_count(0)
                expect(page.locator('.app-shell')).to_have_count(0)
                expect(page.get_by_text("Private operator A", exact=True)).to_have_count(0)
                expect(page.get_by_text("Fixture workspace", exact=True)).to_have_count(0)
                expect(transcript).to_have_count(0)
                expect(page.get_by_text(PROMPT, exact=True)).to_have_count(0)
                expect(page.get_by_text(private_text, exact=True)).to_have_count(0)
                identity = "assistant-fixture"
                page.evaluate(refresh)
                expect(composer).to_be_editable()
                expect(transcript).to_contain_text(private_text)
                expect(composer).to_have_value("")
                # No unsent draft and the new account only has viewer access.
                identity = "other-viewer"
                editor = False
                page.evaluate(refresh)
                expect(page.get_by_text("Session changed. Reload the workspace to continue.", exact=True)).to_be_visible()
                expect(transcript).to_have_count(0)
                expect(page.get_by_text(PROMPT, exact=True)).to_have_count(0)
                expect(page.get_by_text(private_text, exact=True)).to_have_count(0)
                identity = "assistant-fixture"
                editor = True
                page.evaluate(refresh)
                expect(composer).to_be_editable()
                print(f"{theme}: private transcript withdrawn across editor and viewer identity changes PASS")
                expect(composer).to_have_value("")
                assert writes == before and not errors
                identity = "denied-account"
                page.evaluate(refresh)
                expect(page.get_by_text("Session changed. Reload the workspace to continue.", exact=True)).to_be_visible()
                expect(page.locator('.app-shell')).to_have_count(0)
                assert "Private operator A" not in page.locator("body").aria_snapshot()
                assert "Fixture workspace" not in page.locator("body").aria_snapshot()
                with page.expect_response(lambda r: r.url.endswith('/api/auth/session')):
                    page.get_by_role("button", name="Retry access").click()
                expect(page.get_by_role("button", name="Retry access")).to_be_enabled()
                expect(page.locator('.app-shell')).to_have_count(0)
                assert writes == before and not errors
                print(f"{theme}: shell labels withdrawn with shared access and 403 PASS")
                print(f"{theme}: downgrade, changed identity and empty regrant PASS")
            page.close()
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:5173")
    parser.add_argument("--chrome", default="/usr/bin/google-chrome")
    parser.add_argument("--evidence-dir", type=Path)
    args = parser.parse_args()
    run(args.base_url.rstrip("/"), args.chrome, args.evidence_dir)
