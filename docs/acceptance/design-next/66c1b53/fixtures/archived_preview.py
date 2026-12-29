"""Rehearse archival on a newly created disposable workspace."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

import httpx
from playwright.sync_api import expect, sync_playwright

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("out",type=Path)
args=parser.parse_args()
out=args.out
base="http://127.0.0.1:5173"
with httpx.Client(base_url=base,trust_env=False,timeout=20) as client:
    marker=client.get("/__p07_build").raise_for_status().json()
    assert marker["database"]=="isolated synthetic fixture"
    assert marker["source_commit"]=="66c1b5379ce03d9cf7447fa1032f40b01511e416"
    fixture=client.post("/api/workspaces",json={"name":"P07 Archived Rehearsal","blueprint_id":"blank"}).raise_for_status().json()
    workspace=f"/workspaces/{fixture['id']}"
    updated=client.patch(f"/api{workspace}/lifecycle",json={"expected_version":fixture["version"],"status":"archived"}).raise_for_status().json()
    assert updated["archived_at"]
    denial=client.post(f"/api{workspace}/manual-tasks",json={"title":"Archived mutation must fail",
        "expected_result":"Provider offline test","request_id":str(uuid4())})
    assert denial.status_code==409
    assert client.get(f"/api{workspace}/work-inbox?include_summary=true").json()["summary"]["total"]==0
rows=[]
with sync_playwright() as pw,pw.chromium.launch(executable_path="/usr/bin/google-chrome") as browser:
    for theme in ("light","dark"):
        page=browser.new_page(viewport={"width":390,"height":844},color_scheme=theme)
        page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
        page.route("**/*",lambda r:r.continue_() if r.request.method=="GET" and r.request.url.startswith(base+"/") else r.abort())
        for slug in ("overview","assistant"):
            page.goto(base+workspace+"/"+slug,wait_until="networkidle")
            if slug=="overview":
                expect(page.get_by_text("This workspace is archived. You can still explore its recorded work.")).to_be_visible()
                expect(page.get_by_role("textbox",name="Ask the Assistant")).to_have_count(0)
            else:
                expect(page.get_by_text("This workspace is archived. Open a saved conversation from History.")).to_be_visible()
                expect(page.get_by_role("textbox",name="Message the Assistant")).to_have_count(0)
            file=f"archived-{slug}-{theme}-390.png"
            page.screenshot(path=str(out/"screenshots"/file))
            rows.append({"screen":slug,"theme":theme,"width":390,"status":"PASS","artifact":file})
        page.close()
(out/"archived.json").write_text(json.dumps({"profile":"restricted PostgreSQL Local API",
    "archived_write_status":denial.status_code,"published_tasks":0,"cases":rows},indent=2)+"\n")
print("4 archived views passed")
