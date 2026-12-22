"""Check published history pagination and exact staging through React."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from runpy import run_path
from uuid import uuid4

import pytest
from playwright.sync_api import expect, sync_playwright
from agentic_company.config_publications import Publication, _review
from test_model_connections import master_key
from test_run_capabilities import bundle

serve = run_path("docs/acceptance/assets/config-journeys/browser.py")["serve"]


@pytest.mark.parametrize("width,theme", [(320, "light"), (320, "dark"), (390, "light"), (390, "dark")])
def test_publication_history_retains_selected_pin(bundle, width, theme):
    client, wid = bundle["client"], bundle["wid"]
    base = f"/api/workspaces/{wid}/version-control"
    date = datetime.now(timezone.utc)
    resource = str(uuid4())
    refs = {}
    with bundle["factory"].begin() as session:
        for version in range(1, 68):
            shape = {"tool_calling": version != 1}
            if version == 1:
                shape["legacy_field"] = True
            ref = _review(wid, "model_contract", resource, version, shape)["revision"]
            refs[version] = ref
            session.add(Publication(id=ref["revision_id"], workspace_id=wid, kind="model_contract",
                version=version, resource_id=resource, created_at=date + timedelta(seconds=version),
                content_sha256=ref["content_sha256"], author="synthetic", definition_json=json.dumps(shape)))
    client.post(base + "/initialize", json={"request_id": str(uuid4())}).raise_for_status()
    client.post(base + "/branches", json={"request_id": str(uuid4()), "name": "contracts", "source": "main",
        "expected_source_generation": 1, "expected_source_head": None}).raise_for_status()
    output = Path(os.environ["EVIDENCE_DIR"])
    output.mkdir(exist_ok=True)
    with serve(client.app, Path("apps/web/dist").resolve()) as origin, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": width, "height": 844}, color_scheme=theme)
            page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
            page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/") else route.abort())
            page.goto(f"{origin}/workspaces/{wid}/settings")
            page.get_by_text("Native configuration version control", exact=True).click()
            page.locator("label").filter(has_text="Branch").locator("select").first.select_option("contracts")
            page.get_by_role("button", name="Load additional versioned resources").press("Enter")
            selected = page.get_by_label("Extended revision")
            old_id = refs[1]["revision_id"]
            newest_id = refs[67]["revision_id"]
            expect(selected.locator("option", has_text="v1 ·")).to_have_count(0)
            page.get_by_role("button", name="Load older model and MCP publications").press("Enter")
            expect(page.get_by_text("All older publications loaded.", exact=True)).to_be_visible()
            expect(selected.locator(f'option[value="{old_id}"]')).to_have_count(1)
            selected.select_option(newest_id)
            panel = page.get_by_role("region", name="Published definition")
            comparison = panel.get_by_label("Compare with published version")
            comparison.select_option(old_id)
            panel.get_by_text("Changes since published v1", exact=True).press("Enter")
            expect(panel.get_by_text("legacy_field", exact=True)).to_be_visible()
            expect(panel.get_by_text("tool_calling", exact=True)).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            panel.screenshot(path=str(output / f"publication-history-{width}-{theme}.png"))
            page.get_by_role("button", name="Add / replace extended reference").press("Enter")
            page.get_by_label("Commit message").fill("Retain selected publication")
            page.get_by_role("button", name="Commit exact tree").press("Enter")
            expect(page.get_by_text("Recorded. No live configuration was activated.", exact=True)).to_be_visible()
            branch = next(row for row in client.get(base + "/branches").json()["items"] if row["name"] == "contracts")
            commit = client.get(base + "/commits/" + branch["head_commit_id"]).raise_for_status().json()
            assert commit["tree"]["entries"][0]["revision"] == refs[67]
        finally:
            browser.close()
