"""Verify keyboard column jumps do not change the filtered task set."""
import json
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import install

BASE="http://127.0.0.1:5202"
expect.set_options(timeout=15000)
results=[]
with sync_playwright() as pw, pw.chromium.launch(executable_path="/usr/bin/google-chrome", chromium_sandbox=True) as browser:
    for theme in ("light","dark"):
        for width in (390,1366):
            page=browser.new_page(viewport={"width":width,"height":844},color_scheme=theme)
            records=recovery_records()
            errors=install(page,WORKSPACE,records=records)
            page.on("pageerror",lambda e: errors.append(type(e).__name__))
            page.goto(f"{BASE}/workspaces/{WORKSPACE}/tasks",wait_until="domcontentloaded")
            expect(page.locator(".work-inbox-table .work-inbox-row")).to_have_count(3)
            listing=page.locator(".work-inbox-table .work-inbox-row")
            before=sorted(listing.all_text_contents())
            page.get_by_role("button",name="Board",exact=True).press("Enter")
            board=page.get_by_role("region",name="Task board")
            jump=page.get_by_role("combobox",name="Jump to column")
            positions=[]
            for key,locator in [("Home",'[data-column] h3'),("End",'[data-column] h3')]:
                jump.press(key)
                heading=board.locator(locator)
                focused=heading.first if key=="Home" else heading.last
                expect(focused).to_be_focused()
                assert sorted(board.locator(".work-inbox-row").all_text_contents())==before
                positions.append(focused.inner_text())
            page.get_by_role("button",name="List",exact=True).press("Enter")
            expect(listing).to_have_count(3)
            assert sorted(listing.all_text_contents())==before
            assert not errors, errors
            results.append(dict(theme=theme,width=width,headings=positions,task_count=len(before),status="PASS"))
            Path(sys.argv[1]).write_text(json.dumps(results,indent=2)+"\n")
            page.close()
