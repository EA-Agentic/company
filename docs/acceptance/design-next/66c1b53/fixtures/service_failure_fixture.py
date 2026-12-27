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
message = re.compile(r"Could not load this section|Request failed \(500\)|Task status is unavailable")

def persist():
    (out / "matrix.json").write_text(json.dumps({"cases":rows, "artifacts":assets,
        "counts":dict(Counter(entry["status"] for entry in rows))}, indent=2)+"\n")

def capture(page, label):
    path=shots/(label+".png")
    page.screenshot(path=str(path), animations="disabled")
    assets[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()

with sync_playwright() as pw:
    with pw.chromium.launch(executable_path="/usr/bin/google-chrome") as browser:
        for width, height in ():
            for theme in ("light","dark"):
                page=browser.new_page(viewport={"width":width,"height":height},color_scheme=theme)
                page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
                page.route("**/*",lambda r: r.continue_() if r.request.url.startswith(origin+"/")
                           and r.request.method in ("GET","HEAD") else r.abort())
                http_errors=[]
                page.on("response", lambda r: http_errors.append(r.status)
                        if r.url.startswith(origin+"/api/") and r.status>=500 else None)
                for record, wid in fixtures.items():
                    for slug, title in (("overview","Work in focus"),("tasks","Work queue"),("assistant","What would you like to get done?")):
                        row={"evidence_class":"real_disposable_restricted_api","fixture":record,"route":slug,
                             "viewport":[width,height],"theme":theme,"zoom":100}
                        try:
                            http_errors.clear()
                            page.goto(f"{origin}/workspaces/{wid}/{slug}",wait_until="networkidle",timeout=15000)
                            expect(page.get_by_role("heading",name=title,exact=True)).to_be_visible(timeout=5000)
                            row["overflow_css_px"]=page.evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth")
                            row["reported_error"]=page.get_by_text(message).count()
                            row["http_5xx"]=len(http_errors)
                            label=f"service-{record}-{slug}-{theme}-{width}"
                            capture(page,label)
                            row.update(artifact=label+".png",status="PASS" if row["overflow_css_px"]==row["reported_error"]==row["http_5xx"]==0 else "FAIL")
                        except Exception as error:
                            row.update(status="FAIL",error_class=type(error).__name__,
                       assertion=str(error)[:1600])
                        rows.append(row)
                        persist()
                page.close()
        page=browser.new_page(viewport={"width":1366,"height":768},color_scheme="light")
        url=origin+"/workspaces/"+fixtures["populated"]+"/overview"
        row={"evidence_class":"injected_read_failure","route":"overview","viewport":[1366,768],"theme":"light","zoom":100}
        def fail(route):
            route.fulfill(status=503,json={"detail":"Synthetic read unavailable"})
        page.route("**/api/workspaces/*/work-inbox*",fail)
        try:
            page.goto(url)
            section=page.get_by_role("region",name="Your open tasks")
            expect(section.get_by_text("Could not load this section.",exact=True)).to_be_visible()
            expect(section.get_by_text("No open tasks are assigned to you.",exact=True)).to_have_count(0)
            capture(page,"injected-home-read-error")
            page.unroute("**/api/workspaces/*/work-inbox*",fail)
            section.get_by_role("button",name="Try again: Next on your list").focus()
            section.get_by_role("button",name="Try again: Next on your list").press("Enter")
            expect(section.get_by_text("Verify the workshop checklist",exact=True)).to_be_visible()
            row.update(status="PASS",artifact="injected-home-read-error.png")
        except Exception as error:
            row.update(status="FAIL",error_class=type(error).__name__,
                       assertion=str(error)[:1600])
        rows.append(row)
        persist()
print(json.dumps(dict(Counter(entry["status"] for entry in rows))))
