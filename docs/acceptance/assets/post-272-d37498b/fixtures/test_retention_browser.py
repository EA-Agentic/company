import hashlib
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from runpy import run_path

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from agentic_company.db import ManagedArtifactRow
from agentic_company.main import create_app
from test_managed_artifacts import upload

serve=run_path("docs/acceptance/assets/config-journeys/browser.py")["serve"]

@pytest.mark.parametrize("width,theme",[(320,"light"),(390,"dark")])
def test_owner_recovers_from_lost_archive_response(tmp_path,width,theme):
    app=create_app(f"sqlite:///{tmp_path}/retention.db")
    data=b"Fictional standalone private text upload"
    with TestClient(app) as client:
        wid=client.post("/api/workspaces",json={"name":"Disposable retention fixture","blueprint_id":"blank"}).raise_for_status().json()["id"]
        aid=upload(client,wid,data).raise_for_status().json()["id"]
        with app.state.security.factory.begin() as session:
            session.get(ManagedArtifactRow,aid).created_at=datetime.now(timezone.utc)-timedelta(days=110)
        resource=f"/api/workspaces/{wid}/artifacts/{aid}/content"
        with serve(app,Path("apps/web/dist").resolve()) as url, sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ["CHROME_EXECUTABLE"])
            page=browser.new_page(viewport={"width":width,"height":844},color_scheme=theme)
            page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
            archive_commits=[]
            def route_request(route):
                if not route.request.url.startswith(url+"/"):
                    return route.abort()
                if route.request.method=="POST" and "/operations/retention/" in route.request.url:
                    body=route.request.post_data_json
                    if body["confirm_action"]=="archive":
                        response=route.fetch()
                        assert response.status==200
                        archive_commits.append(response.json()["generation"])
                        return route.abort()
                route.continue_()
            page.route("**/*",route_request)
            page.goto(f"{url}/workspaces/{wid}/settings")
            page.locator("#operations > summary").click()
            page.get_by_text("Archive or restore a private text upload",exact=True).press("Enter")
            page.get_by_label("Artifact ID",exact=True).fill(aid)
            page.get_by_role("button",name="Review current state",exact=True).press("Enter")
            expect(page.get_by_text(hashlib.sha256(data).hexdigest(),exact=True)).to_be_visible()
            assert client.get(resource).content==data
            page.get_by_role("button",name="Archive this file",exact=True).press("Enter")
            expect(page.get_by_text("Outcome unconfirmed.",exact=False)).to_be_visible()
            assert archive_commits==[1] and client.get(resource).status_code==404
            page.get_by_role("button",name="Review current state",exact=True).press("Enter")
            expect(page.get_by_role("button",name="Restore this file",exact=True)).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            out=Path(os.environ["EVIDENCE_DIR"]); out.mkdir(exist_ok=True)
            page.screenshot(path=str(out/f"restore-{width}-{theme}.png"))
            page.get_by_role("button",name="Restore this file",exact=True).press("Enter")
            expect(page.get_by_text("Recorded generation 2. Current status: active.",exact=True)).to_be_visible()
            assert client.get(resource).content==data
            browser.close()
