import json
import os
from pathlib import Path
from runpy import run_path
from uuid import uuid4

import pytest
from playwright.sync_api import expect, sync_playwright
from test_model_connections import master_key
from test_run_capabilities import bundle

serve = run_path("docs/acceptance/assets/config-journeys/browser.py")["serve"]


@pytest.mark.parametrize("width,theme",[(320,"light"),(320,"dark"),(390,"light"),(390,"dark")])
def test_publish_and_pin(bundle, monkeypatch, width, theme):
    client, wid = bundle["client"], bundle["wid"]
    workspace = f"/api/workspaces/{wid}"
    base = workspace + "/version-control"
    endpoint = "https://fixture.example.invalid/mcp"
    monkeypatch.setenv("AGENTIC_COMPANY_APPROVED_MCP_URLS", json.dumps([endpoint]))
    version = 1

    def response(_host, _path, method, raw, _headers, _timeout, _limit, _types, *, metadata):
        assert method == "POST"
        request = json.loads(raw)
        metadata["status"] = 200
        if request["method"] == "notifications/initialized":
            metadata["status"] = 202
            return b"", ""
        result = {"protocolVersion":"2025-11-25","capabilities":{"tools":{}}} if request["method"] == "initialize" else {
            "tools":[{"name":"private_tool_name","description":"Private schema prose",
                      "inputSchema":{"type":"object","properties":{f"field_{version}":{"type":"string"}}}}]}
        return json.dumps({"jsonrpc":"2.0","id":request["id"],"result":result}).encode(), "application/json"

    monkeypatch.setattr("agentic_company.mcp_registry._request_https", response)
    catalog = client.post(workspace + "/mcp-servers", json={"name":"Private catalog label", "endpoint":endpoint}).raise_for_status().json()
    discovery = workspace + f"/mcp-servers/{catalog['id']}/discover"
    client.post(discovery,json={"expected_version":1}).raise_for_status()
    candidates = client.get(base + "/contract-candidates").raise_for_status().json()["items"]
    old = next(c for c in candidates if c["source_id"] == catalog["id"])
    model = next(c for c in candidates if c["source_id"] == bundle["model_record"])
    client.post(base+"/initialize",json={"request_id":str(uuid4())}).raise_for_status()
    client.post(base+"/branches",json={"request_id":str(uuid4()),"name":"contracts","source":"main",
        "expected_source_generation":1,"expected_source_head":None}).raise_for_status()
    pdir=Path(os.environ["EVIDENCE_DIR"]); pdir.mkdir(exist_ok=True)
    with serve(client.app,Path("apps/web/dist").resolve()) as url, sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ["CHROME_EXECUTABLE"])
        page=browser.new_page(viewport={"width":width,"height":844},color_scheme=theme)
        page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
        page.route("**/*",lambda route: route.continue_() if route.request.url.startswith(url+"/") else route.abort())
        page.goto(f"{url}/workspaces/{wid}/settings")
        page.get_by_text("Native configuration version control",exact=True).click()
        page.get_by_text("Publish a model or MCP contract",exact=True).press("Enter")

        def publish(candidate):
            ref=candidate["review"]["revision"]
            page.get_by_role("button",name="Load private sources").press("Enter")
            page.get_by_label("Source version").select_option(ref["revision_id"])
            page.get_by_role("button",name="Publish this version to workspace readers").press("Enter")
            expect(page.get_by_text("Published. Load additional versioned resources",exact=False)).to_be_visible()
            payload={**{"kind":ref["resource_kind"],"source_id":candidate["source_id"]},
                     "version":ref["revision_number"],"expected_sha256":ref["content_sha256"]}
            assert client.post(base+"/contract-publications",json=payload).raise_for_status().json()==candidate["review"]
            return payload

        publish(model)
        old_payload=publish(old)
        version=2
        client.post(discovery,json={"expected_version":2}).raise_for_status()
        assert client.post(base+"/contract-publications",json=old_payload).status_code==409
        newest=next(c for c in client.get(base+"/contract-candidates").json()["items"] if c["source_id"]==catalog["id"])
        publish(newest)
        page.locator("label").filter(has_text="Branch").locator("select").first.select_option("contracts")
        page.get_by_role("button",name="Load additional versioned resources").press("Enter")
        select=page.get_by_label("Extended revision")
        select.select_option(newest["review"]["revision"]["revision_id"])
        panel=page.get_by_role("region", name="Published definition")
        panel.locator("summary").press("Enter")
        assert "schema_sha256" in panel.inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        panel.screenshot(path=str(pdir/f"published-diff-{width}-{theme}.png"))
        select.select_option(old["review"]["revision"]["revision_id"])
        page.get_by_role("button",name="Add / replace extended reference").press("Enter")
        page.get_by_label("Commit message").fill("Pin reviewed historical catalog")
        page.get_by_role("button",name="Commit exact tree").press("Enter")
        expect(page.get_by_text("Recorded. No live configuration was activated.",exact=True)).to_be_visible()
        branch=next(b for b in client.get(base+"/branches").json()["items"] if b["name"]=="contracts")
        assert branch["generation"]==2
        commit=base+"/commits/"+branch["head_commit_id"]
        stored=client.get(commit).raise_for_status().json()
        assert stored["tree"]["entries"][0]["revision"]==old["review"]["revision"]
        portable=client.get(commit+"/portable").raise_for_status()
        snapshots=client.get(base+"/extended-resources").raise_for_status()
        for hidden in (endpoint,catalog["id"],"Private catalog label","private_tool_name","Private schema prose","field_2",bundle["model"]):
            assert hidden not in snapshots.text and hidden not in portable.text
        browser.close()
