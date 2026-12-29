"""Check both private source registries and safe rejection of malformed pages."""
from collections import Counter
import json
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlparse
from playwright.sync_api import expect, sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import install

out=Path(sys.argv[1])
origin="http://127.0.0.1:5193"
kinds=("model_contract","mcp_catalog")
fragment={"revision_number":1,"content_sha256":"a"*64,"workspace_id":WORKSPACE}
samples={k:[{"name":f"Private fixture {k} {i:02}","source_id":f"{k}-{i:02}","review":{
    "execution_authority":False,"definition":{"synthetic":True},
    "revision":{**fragment,"resource_kind":k,"revision_id":f"{k}-revision-{i:02}","resource_id":f"{k}-{i:02}"}}}
    for i in range(67)] for k in kinds}
rows=[]
with sync_playwright() as pw, pw.chromium.launch(executable_path="/usr/bin/google-chrome") as browser:
    for theme in ("light","dark"):
        page=browser.new_page(viewport={"width":390,"height":844},color_scheme=theme,service_workers="block")
        page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
        page.route("**/*",lambda route:route.continue_() if route.request.method=="GET" and route.request.url.startswith(origin+"/") else route.abort())
        rec=recovery_records()
        rec["capabilities"]=dict(rec["capabilities"],manage=True,edit=True)
        rec.update({"version-control/branches":{"items":[],"initialized":True,"partial":False},
                      "version-control/changes":{"items":[],"next_before":None}})
        unexpected=install(page,WORKSPACE,records=rec,workspace_name="Private source fixture", http_errors={
            "model-runs/unknown":404, "model-connections/budget-policy/current":404})
        observations=[]
        fixture={"invalid":None,"during":None}

        def reply(route):
            q=parse_qs(urlparse(route.request.url).query)
            kind=q.get("source_kind",[None])[0]
            after=q.get("after",[None])[0]
            assert route.request.method=="GET"
            limits=(kind,) if kind else kinds
            table=[]
            cursors={}
            for k in limits:
                expected={p["source_id"]:i for i,p in enumerate(samples[k])}
                offset=expected[after]+1 if after else 0
                items=samples[k][offset:offset+32]
                table.extend(items)
                if offset+len(items)<len(samples[k]):
                    cursors[k]=items[-1]["source_id"]
            inv=fixture["invalid"] if (("later" if kind else "initial")==fixture["during"]) else None
            if inv=="duplicate":
                table.append(table[0])
            if inv=="workspace":
                row=table[0]
                table[0]={**row,"name":"Disallowed fixture","review":{**row["review"],"revision":{
                    **row["review"]["revision"],"workspace_id":"unrelated-synthetic-scope"}}}
            if inv=="cursor":
                cursors[limits[0]]="wrong-final-anchor"
            if inv=="kind":
                table[0]=samples["mcp_catalog"][0]
            observations.append({"kind":kind,"continuation":bool(after),"rows":len(table),"fault":inv})
            route.fulfill(json={"items":table,"truncated":bool(cursors),"continuations":cursors})

        page.route("**/version-control/contract-candidates*",reply)
        row={"theme":theme}
        try:
            page.goto(f"{origin}/workspaces/{WORKSPACE}/settings",wait_until="networkidle")
            page.get_by_text("Native configuration version control",exact=True).click()
            page.get_by_text("Publish a model or MCP contract",exact=True).click()
            panel=page.locator(".config-repository")
            load=panel.get_by_role("button",name="Load private sources")
            choices=panel.get_by_role("combobox",name="Source version").locator("option")
            model=panel.get_by_role("button",name="Load more model profiles")
            mcp=panel.get_by_role("button",name="Load more MCP catalogs")
            for inv in ("workspace","duplicate","cursor"):
                fixture.update(invalid=inv,during="initial")
                load.click()
                expect(panel.get_by_role("alert")).to_be_visible()
                expect(choices).to_have_count(1)
            fixture.update(invalid=None,during=None)
            load.click()
            expect(choices).to_have_count(65)
            fixture.update(invalid="kind",during="later")
            model.click()
            expect(panel.get_by_role("alert")).to_be_visible()
            expect(choices).to_have_count(65)
            fixture.update(invalid=None,during=None)
            model.click()
            expect(choices).to_have_count(97)
            model.click()
            expect(choices).to_have_count(100)
            expect(model).to_have_count(0)
            mcp.click()
            expect(choices).to_have_count(132)
            mcp.click()
            expect(choices).to_have_count(135)
            expect(mcp).to_have_count(0)
            shot=f"configuration-sources-{theme}.png"
            page.screenshot(path=str(out/shot),animations="disabled")
            rec["capabilities"]=dict(rec["capabilities"],role="viewer",edit=False,manage=False,review=False,operations=[])
            page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
            expect(page.get_by_text("Publish a model or MCP contract",exact=True)).to_have_count(0)
            expect(choices).to_have_count(0)
            assert not unexpected, unexpected
            row.update(status="PASS",models=67,catalogs=67,capture=shot)
        except Exception as error:
            row.update(status="FAIL",error=type(error).__name__,observation=str(error)[:700],unexpected=unexpected[:4])
        row["requests"]=observations
        rows.append(row)
        (out/"report.json").write_text(json.dumps(rows,indent=2)+"\n")
        page.close()
print(dict(Counter(x["status"] for x in rows)))
sys.exit(int(any(x["status"]!="PASS" for x in rows)))
