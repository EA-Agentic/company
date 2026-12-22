import os
from pathlib import Path
from runpy import run_path

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright
from agentic_company.chat_model_worker import ChatModelWorker
from agentic_company.conversation_compaction import SUMMARY_REQUEST
from agentic_company.conversation_context import ConversationAuthoritySettings
from agentic_company.main import create_app
from test_chat_dispatch import result
from test_chat_execution_path import start_body
from test_chat_transcript import add_message_turn
from test_conversation_compaction import _thread
from test_model_connections import master_key

serve = run_path("docs/acceptance/assets/config-journeys/browser.py")["serve"]

@pytest.mark.parametrize("width,theme",[(320,"light"),(390,"dark")])
def test_summary_from_private_conversation(tmp_path,master_key,width,theme):
    db=f"sqlite:///{tmp_path}/summary.db"
    app=create_app(db)
    with TestClient(app) as client:
        wid,model,cid,base,_,_,_,_,_=_thread(client,app,5)
        sends=[]
        def send(_url,_key,payload,**_kwargs):
            sends.append(payload["messages"][-1]["content"])
            return result(model["model_id"])
        def dispatch(tid):
            quote=client.get(base+"/readiness",params={"turn_id":tid}).raise_for_status().json()
            assert quote["ready"] and len(quote["context_sha256"])==64
            return client.post(base+f"/turns/{tid}/start",json={**start_body(quote),
                "expected_context_sha256":quote["context_sha256"]}).raise_for_status().json()["run_id"]
        with serve(app,Path("apps/web/dist").resolve()) as url, sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ["CHROME_EXECUTABLE"])
            page=browser.new_page(viewport={"width":width,"height":844},color_scheme=theme)
            page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
            writes=[]
            def guard(route):
                if not route.request.url.startswith(url+"/"):
                    return route.abort()
                if route.request.method in ("POST","PUT","DELETE","PATCH"):
                    writes.append(route.request.url)
                route.continue_()
            page.route("**/*",guard)
            path=f"{url}/workspaces/{wid}/conversations/{cid}"
            page.goto(path)
            page.get_by_text("Prepare a summary for later turns",exact=True).press("Enter")
            page.get_by_role("button",name="Insert summary request").press("Enter")
            expect(page.get_by_label("Your message")).to_have_value(SUMMARY_REQUEST)
            expect(page.get_by_label("Your message")).to_be_focused()
            assert writes==[] and sends==[]
            recent,turn,_=add_message_turn(client,wid,cid,SUMMARY_REQUEST)
            producer=dispatch(turn["id"])
            worker=ChatModelWorker(db,ConversationAuthoritySettings("local"),send=send)
            try:
                assert worker.run_once() and not worker.run_once()
                assert sends==[SUMMARY_REQUEST]
                follow, next_turn,_=add_message_turn(client,wid,cid,"Continue the scoped synthetic work.")
                page.reload()
                page.get_by_text("Start Agent response",exact=True).last.press("Enter")
                comp=page.get_by_text("Optional conversation compaction",exact=True).last
                comp.press("Enter")
                controls=comp.locator("..")
                controls.locator("select").select_option(follow["id"])
                controls.get_by_role("button",name="Load older source").press("Enter")
                controls.get_by_label("Use the completed summary",exact=False).check()
                expect(controls.get_by_text(producer,exact=True)).to_be_visible()
                controls.get_by_label("Current constraints to preserve").fill("Keep the work read only.")
                controls.get_by_role("button",name="Preview",exact=False).click()
                controls.get_by_label("I reviewed the model summary",exact=False).check()
                controls.get_by_role("button",name="Pin reviewed compaction",exact=True).click()
                expect(page.get_by_text("Reviewed compaction is pinned to this turn.",exact=False).last).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                out=Path(os.environ["EVIDENCE_DIR"]); out.mkdir(exist_ok=True)
                page.screenshot(path=str(out/f"summary-{width}-{theme}.png"))
                dispatch(next_turn["id"])
                assert worker.run_once() and not worker.run_once()
                assert sends==[SUMMARY_REQUEST,follow["content"]]
            finally:
                worker.engine.dispose()
                browser.close()
