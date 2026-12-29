"""Verify Agent history withdrawal across exact paginated reads with draft-free fixtures."""
import json
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import install

BASE="http://127.0.0.1:5202"
expect.set_options(timeout=15000)
results=[]
with sync_playwright() as pw, pw.chromium.launch(executable_path="/usr/bin/google-chrome", chromium_sandbox=True) as browser:
    for theme in ("light","dark"):
        page=browser.new_page(viewport={"width":390,"height":844},color_scheme=theme)
        records=recovery_records()
        agent=records["organization/agents"][0]["id"]
        root=f"organization/agents/{agent}/revisions"
        errors=install(page,WORKSPACE,records=records,http_errors={
            f"model-connections/agent-bindings/{agent}":404,
            f"organization/agents/{agent}/tool-grants":404})
        page.on("pageerror",lambda e: errors.append(type(e).__name__))
        state={"kind":"valid"}
        def response(route):
            request=route.request
            assert request.method=="GET" and request.url.startswith(BASE+"/")
            older=parse_qs(urlsplit(request.url).query).get("before_version")
            if older:
                assert older==["3"]
            version=2 if older else 3
            mode=state["kind"] if older else "valid"
            row=dict(workspace_id=WORKSPACE,resource_id=agent,resource_kind="agent",schema_version=1,
                     revision_id=f"v{version}",revision_number=version,content_sha256=str(version)*64,
                     current=not older or mode=="duplicate-current")
            if mode=="malformed":
                row["revision_id"]=""
            if mode=="wrong-workspace":
                row["workspace_id"]="outside-fixture"
            route.fulfill(json=dict(items=[row],current_profile_version=4 if mode=="changed-head" else 3,
                                   current_recorded=True,next_before_version=None if older else 3))
        page.route("**/"+root+"*",response)
        page.goto(f"{BASE}/workspaces/{WORKSPACE}/team/agents/{agent}",wait_until="domcontentloaded")
        page.get_by_role("button",name="History",exact=True).press("Enter")
        panel=page.get_by_role("region",name="Resource revision history")
        older=panel.get_by_role("button",name="Load older revisions")
        current=panel.get_by_text("Current profile v3",exact=False)
        history=panel.locator(".resource-history-list li")
        for mode in ("valid","changed-head","malformed","wrong-workspace","duplicate-current"):
            state["kind"]=mode
            expect(current).to_be_visible()
            expect(history).to_have_count(1)
            older.press("Enter")
            if mode=="valid":
                expect(history).to_have_count(2)
                expect(panel.get_by_role("alert")).to_have_count(0)
            else:
                expect(panel.get_by_role("alert")).to_contain_text("History unavailable")
                expect(history).to_have_count(0)
                expect(panel.get_by_role("combobox",name="From revision")).to_have_count(0)
            results.append(dict(theme=theme,case=mode,status="PASS"))
            Path(sys.argv[1]).write_text(json.dumps(results,indent=2)+"\n")
            panel.get_by_role("button",name="Refresh history").press("Enter")
        assert not errors, errors
        page.close()
