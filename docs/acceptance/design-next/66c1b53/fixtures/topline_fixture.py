"""Reproduce the narrow Mission result and Work placement on a synthetic fixture."""
from collections import Counter
import json
from pathlib import Path
import sys
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records, work_summary_fixture
from ux1_responsive_fixtures import MISSION, install

out = Path(sys.argv[1])
origin = sys.argv[2]
out.mkdir(parents=True, exist_ok=True)
results = []
with sync_playwright() as pw, pw.chromium.launch(executable_path="/usr/bin/google-chrome") as browser:
    profiles = [("light", 320), ("light", 320), ("light", 390), ("dark", 390)]
    for index, (theme, width) in enumerate(profiles):
        height = 900 if width == 320 else 844
        page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=theme)
        page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
        records = recovery_records()
        records["work-inbox"]["summary"] = work_summary_fixture(records["work-inbox"]["items"], None)
        install(page, WORKSPACE, records=records, workspace_name="Launch Workshop")
        errors = []
        page.on("console", lambda entry: errors.append(entry.text[:320]) if entry.type == "error" else None)
        page.on("response", lambda r: errors.append(f"{r.status} {urlparse(r.url).path}") if r.status >= 400 else None)
        route = f"{origin}/workspaces/{WORKSPACE}"
        for label, slug in (("mission", f"missions/{MISSION}"), ("work", "tasks")):
            errors.clear()
            row = {"screen": label, "viewport": [width,height], "theme": theme, "repeat": index+1}
            try:
                page.goto(f"{route}/{slug}", wait_until="networkidle")
                if label == "mission":
                    expect(page.get_by_role("heading", name="Results from this mission")).to_be_visible()
                    expect(page.locator(".mission-result-preview")).to_contain_text("Preview release · source review")
                    page.get_by_role("button", name="Local validation report", exact=False).click()
                    expect(page.locator(".mission-result-preview")).to_contain_text("Reported at task version 2")
                    expect(page.get_by_role("link", name="Download report")).to_have_count(0)
                else:
                    first = page.locator(".work-inbox-row").first
                    expect(first).to_be_visible()
                    row["first_row_top_css_px"] = round(first.bounding_box()["y"],1)
                    row["visible_searches"] = page.locator("input[type=search]:visible").count()
                    row["horizontal_overflow"] = page.evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth")
                    assert row["visible_searches"]==1 and row["horizontal_overflow"]==0
                row["status"] = "PASS"
            except Exception as error:
                row.update(status="FAIL",error_class=type(error).__name__,observation=str(error)[:1100])
            row["errors"] = list(errors)
            row["capture"] = f"topline-{label}-{theme}-{width}-{index+1}.png"
            page.screenshot(path=str(out/row["capture"]),animations="disabled")
            results.append(row)
        page.close()
(out/"topline.json").write_text(json.dumps(results,indent=2)+"\n")
counts = Counter(x["status"] for x in results)
print(dict(counts))
sys.exit(int(counts["FAIL"]>0))
