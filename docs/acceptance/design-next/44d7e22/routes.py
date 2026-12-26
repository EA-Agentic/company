"""Record scoped production-asset rendering on a running disposable preview."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
import time

from playwright.sync_api import expect, sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import install, sections, STAMP, MISSION, TASK

out = Path(sys.argv[1])
shots = out / "screenshots"
shots.mkdir(exist_ok=True)
fixtures = json.loads((out / "preview-workspaces.json").read_text())
origin = "http://127.0.0.1:5173"
rows = []
assets = {}
sizes = [(1366,768), (1440,900), (1024,768), (768,1024), (390,844), (320,740)]
message = re.compile("Could not load this section|500|Task status is unavailable")

def persist():
    (out / "matrix.json").write_text(json.dumps({"cases":rows, "artifacts":assets,
        "counts":dict(Counter(entry["status"] for entry in rows))}, indent=2)+"\n")

def capture(page, label):
    path=shots/(label+".png")
    page.screenshot(path=str(path), animations="disabled")
    assets[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()

with sync_playwright() as pw:
    with pw.chromium.launch(executable_path="/tmp/chromium") as browser:
        for (width,height) in sizes:
            for theme in ("light","dark"):
                page=browser.new_page(viewport={"width":width,"height":height},color_scheme=theme,service_workers="block")
                page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
                pending=recovery_records()
                pending.update({"routines":dict(items=[],next_before=None),
                    "version-control/branches":dict(items=[],initialized=False,partial=False),
                    "version-control/changes":dict(items=[],next_before=None),f"missions/{MISSION}/tasks/{TASK}/native-run":None})
                unexpected=install(page,WORKSPACE,records=pending,workspace_name="Design rehearsal workspace")
                page.route("**/api/workspaces",lambda r:r.fulfill(json=[dict(id=WORKSPACE,
                   name="Design rehearsal workspace",description="",blueprint_id="fixture-company",created_at=STAMP)])
                   if r.request.method=="GET" else r.abort())
                errors=[]
                page.on("pageerror",lambda exc:errors.append(type(exc).__name__))
                for n,slug in enumerate(["directory"] + sections(),1):
                    errors.clear()
                    unexpected.clear()
                    name=f"{n:02d}-{slug.split('/')[0]}"
                    row={"evidence_class":"intercepted_synthetic_reads","route":name,
                         "viewport":[width,height],"theme":theme,"zoom":100}
                    try:
                        path="/" if slug=="directory" else f"/workspaces/{WORKSPACE}/{slug}"
                        page.goto(origin+path,wait_until="networkidle",timeout=12000)
                        expect(page.get_by_role("main").first).to_be_visible(timeout=5000)
                        page.evaluate("document.fonts.ready")
                        page.wait_for_timeout(160)
                        row["overflow_css_px"]=page.evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth")
                        row["alert_count"]=page.locator("[role=alert]").count()
                        row["script_errors"]=len(errors)
                        row["unmatched_fixture_reads"]=len(unexpected)
                        if (width,height) in ((1366,768),(390,844)):
                            label=f"fixture-{name}-{theme}-{width}"
                            capture(page,label)
                            row["artifact"]=label+".png"
                        row["status"]="PASS" if not any(row[k] for k in ("overflow_css_px","alert_count","script_errors",
                                                                          "unmatched_fixture_reads")) else "FAIL"
                    except Exception as error:
                        row.update(status="FAIL",error_class=type(error).__name__)
                    rows.append(row)
                    persist()
                page.close()
