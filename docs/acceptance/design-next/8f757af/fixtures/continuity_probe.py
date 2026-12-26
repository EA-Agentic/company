"""Measure registered Home and Work follow-up cases on reference and candidate."""
import hashlib
import json
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records, work_summary_fixture
from ux1_responsive_fixtures import install

out = Path(sys.argv[1])
rows = []
with sync_playwright() as pw, pw.chromium.launch(executable_path="/usr/bin/google-chrome") as browser:
    for label, port in (("reference",5188),("candidate",5173)):
        for theme in ("light","dark"):
            page=browser.new_page(viewport={"width":390,"height":844},color_scheme=theme)
            page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
            records=recovery_records()
            records["work-inbox"]["summary"]=work_summary_fixture(records["work-inbox"]["items"], None)
            install(page,WORKSPACE,records=records,workspace_name="Launch Workshop")
            row={"source":label,"theme":theme,"width":390,"surface_cases":{}}
            base=f"http://127.0.0.1:{port}/workspaces/{WORKSPACE}"
            page.goto(base+"/overview",wait_until="networkidle")
            box=page.get_by_role("textbox",name="Ask the Assistant")
            page.get_by_role("button",name="Prepare a brief",exact=True).press("Enter")
            expect(box).to_have_value("Help me prepare a brief for ")
            expect(box).to_be_focused()
            box.fill("Synthetic operator note")
            page.get_by_role("button",name="Plan a project",exact=True).press("Enter")
            expect(box).to_be_focused()
            row["surface_cases"]["home_example"]={"empty_draft_inserted":True,
                "previous_draft_unchanged":box.input_value()=="Synthetic operator note",
                "visible_status_messages":page.locator("main [role=status]:visible, main [role=alert]:visible").count()}
            page.goto(base+"/tasks",wait_until="networkidle")
            first=page.locator(".work-inbox-row").first
            expect(first).to_be_visible()
            row["surface_cases"]["work_search"]={
                "first_row_top_css_px":round(first.bounding_box()["y"],1),
                "matching_rows":page.locator(".work-inbox-row").count(),
                "visible_searches":page.locator("input[type=search]:visible").count(),
                "overflow_css_px":page.evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth")}
            page.get_by_role("button",name="Filters",exact=False).first.scroll_into_view_if_needed()
            name=f"work-search-{label}-{theme}-390.png"
            path=out/"screenshots"/name
            page.screenshot(path=str(path),animations="disabled")
            row["artifact"]={"name":name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
            rows.append(row)
            page.close()
(out/"continuity.json").write_text(json.dumps(rows,indent=2)+"\n")
print(len(rows),"reference and candidate continuity samples")
