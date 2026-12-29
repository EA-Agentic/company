"""Recheck UX-22 selection and map fallback with growing synthetic data."""
from collections import Counter
import json
from pathlib import Path
import sys
from urllib.parse import urlparse
from playwright.sync_api import expect, sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import install

out=Path(sys.argv[1])
origin="http://127.0.0.1:5193"
rows=[]
with sync_playwright() as pw, pw.chromium.launch(executable_path="/usr/bin/google-chrome") as browser:
    for width,height in ((320,740),(390,844),(1366,768)):
        for theme in ("light","dark"):
            page=browser.new_page(viewport={"width":width,"height":height},color_scheme=theme,service_workers="block")
            page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
            page.route("**/*",lambda route:route.continue_() if route.request.method=="GET" and route.request.url.startswith(origin+"/") else route.abort())
            records=recovery_records()
            seed=records['organization/agents'][0]
            profiles=[dict(seed,id=f"00000000-0000-4000-8000-{6000+i:012}",name=f"Cohort {i:02}",role="Test profile",
                           enabled=True,capabilities=["research"]) for i in range(84)]
            team={"id":"00000000-0000-4000-8000-000000007000","name":"Synthetic membership",
                  "member_ids":[profiles[13]["id"]]}
            records.update({"organization/agents": profiles[:27], "organization/teams":[team],
                            "organization/relations":[], "organization/collaborations":[]})
            errors=install(page,WORKSPACE,records=records,workspace_name="Team refresh fixture", http_errors={
                "model-runs/unknown":404, "model-connections/budget-policy/current":404})
            page.on("pageerror",lambda e: errors.append(type(e).__name__))
            row={"width":width,"theme":theme}
            try:
                base=f"{origin}/workspaces/{WORKSPACE}/team"
                page.goto(base,wait_until="networkidle")
                page.get_by_text("Explore configured team structure",exact=True).press("Enter")
                explorer=page.get_by_role("region",name="Team structure")
                filter=explorer.get_by_role("searchbox",name="Find an Agent")
                filter.fill("Cohort")
                explorer.get_by_role("button",name="Next profiles").press("Enter")
                expect(explorer.get_by_role("status").filter(has_text="Page 2 of 3")).to_be_visible()
                explorer.get_by_role("button",name="Cohort 13",exact=False).press("Enter")
                expect(explorer.get_by_role("heading",name="Cohort 13",exact=True)).to_be_visible()
                expect(explorer.get_by_text("Synthetic membership",exact=True).last).to_be_visible()
                compact=width < 1161
                if compact:
                    expect(page.get_by_role("dialog",name="Selected profile")).to_be_visible()
                    page.keyboard.press("Escape")
                    expect(page.get_by_role("dialog",name="Selected profile")).to_have_count(0)
                    row["compact_inspector_dismissed_by_escape"]=True
                active_map=explorer.get_by_role("button",name="Map",exact=True)
                active_map.press("Enter")
                expect(active_map).to_have_attribute("aria-pressed","true")
                records["organization/agents"]=profiles
                page.get_by_role("button",name="Refresh activity",exact=True).press("Enter")
                expect(active_map).to_be_disabled()
                expect(explorer.get_by_role("button",name="List",exact=True)).to_have_attribute("aria-pressed","true")
                expect(explorer.get_by_role("status").filter(has_text="Page 2 of 7")).to_be_visible()
                if not compact:
                    expect(explorer.get_by_role("heading",name="Cohort 13",exact=True)).to_be_visible()
                    row["map_fallback_retained_selected_page"]=True
                row["map_fallback_page_two"]=True
                s=f"team-{width}-{theme}-fallback.png"
                page.screenshot(path=str(out/s),animations="disabled")
                row["capture"]=s
                records["organization/agents"]=profiles[:10]
                page.get_by_role("button",name="Refresh activity",exact=True).press("Enter")
                expect(explorer.get_by_role("status").filter(has_text="10 of 10 profiles")).to_be_visible()
                expect(explorer.get_by_role("heading",name="Cohort 13",exact=True)).to_have_count(0)
                expect(explorer.get_by_role("complementary",name="Selected profile")).to_have_count(0)
                expect(active_map).to_be_enabled()
                row["removed_selection_cleared"]=not compact
                # Check the regular route and return before the operator loses editing.
                if compact:
                    page.get_by_role("button",name="Open workspace navigation").click()
                page.get_by_role("link",name="Home",exact=True).filter(visible=True).first.click()
                page.go_back()
                expect(page).to_have_url(base)
                expect(page.locator(".organization-agent-card").first).to_be_visible()
                records["capabilities"]=dict(records["capabilities"],role="viewer",edit=False,manage=False,review=False,operations=[])
                page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                expect(page.locator(".organization-agent-actions a")).to_have_count(0)
                assert not errors, errors
                row["status"]="PASS"
            except Exception as error:
                row.update(status="FAIL",error=type(error).__name__,observation=str(error)[:600])
            rows.append(row)
            (out/"report.json").write_text(json.dumps(rows,indent=2)+"\n")
            page.close()
print(dict(Counter(x["status"] for x in rows)))
sys.exit(int(any(x["status"]!="PASS" for x in rows)))
