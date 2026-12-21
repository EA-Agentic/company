"""Follow exact native candidate evaluation with production React and a disposable API."""
import argparse
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from acceptance_spa import serve
from smoke_workspace_journeys_browser import isolated_environment, loopback_sockets


def check(args, width, theme):
    with tempfile.TemporaryDirectory() as temp:
        violations = []
        root = Path(temp)
        with patch.dict(os.environ, isolated_environment(root), clear=True), loopback_sockets(violations):
            from agentic_company.main import create_app
            from test_m7_native_evaluation import candidate, suite, accept_suite, evaluation_body, ok

            app = create_app(f"sqlite:///{root / 'evaluation.db'}")
            with TestClient(app) as client:
                created = ok(client.post("/api/workspaces", json={"name": "Evaluation workshop", "blueprint_id": "blank"}))
                prefix = f"/api/workspaces/{created['id']}"
                change = candidate(client, prefix)
                definition = suite(client, prefix, required_external=["live_model_quality"],
                                   mode="synthetic_shadow", cohort_percent=30,
                                   optional_cases=["policy.explicit_deny"])
                ok(accept_suite(client, prefix, definition))
                run = ok(client.post(prefix + "/evaluation/runs", json=evaluation_body(change, definition)))
                before = run["receipt_sha256"]
                with serve(app, args.dist.resolve()) as origin, sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=args.chrome, headless=True)
                    page = browser.new_page(viewport={"width": width, "height": 850}, color_scheme=theme)
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.route("**/*", lambda route: route.continue_()
                               if route.request.url.startswith(origin + "/") else route.abort())
                    page.set_default_timeout(10000)
                    page.goto(origin + prefix.removeprefix("/api") + "/settings", wait_until="networkidle")
                    page.get_by_text("Native configuration version control", exact=True).press("Enter")
                    page.get_by_role("button", name="Inspect exact candidate").press("Enter")
                    panel = page.get_by_role("region", name="Candidate evaluation")
                    panel.get_by_role("heading", name="Recorded evaluation").wait_for()
                    assert panel.get_by_text(before, exact=True).is_visible()
                    assert panel.get_by_text("Required blockers: live_model_quality").is_visible()
                    assert panel.get_by_role("button", name="Review exact evaluation").is_disabled()
                    recheck = panel.get_by_role("button", name="Recheck recorded cases")
                    with page.expect_response(lambda response: response.url.endswith(f"/runs/{run['id']}/recheck")) as response:
                        recheck.press("Enter")
                    assert response.value.status == 200 and response.value.json()["matches_recorded"]
                    assert panel.get_by_text("Recheck matched the recorded cases.", exact=False).is_visible()
                    assert panel.get_by_role("button", name="Review exact evaluation").is_disabled()
                    if args.output:
                        args.output.mkdir(parents=True, exist_ok=True)
                        page.get_by_text("Required blockers: live_model_quality").scroll_into_view_if_needed()
                        page.screenshot(path=args.output / f"evaluation-{width}-{theme}.png")
                    assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
                    assert not errors and not violations
                    assert len(ok(client.get(prefix + "/evaluation/runs"))["items"]) == 1
                    assert ok(client.get(prefix + "/evaluation/changes/" + change["id"]))[
                        "evaluation"]["receipt_sha256"] == before
                    browser.close()
    print(json.dumps({"width": width, "theme": theme, "status": "PASS",
                      "external_check": "not_run", "provider_calls": 0, "new_receipts": 0}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=Path("apps/web/dist"))
    parser.add_argument("--chrome", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    for width in (320, 390, 1366):
        for theme in ("light", "dark"):
            check(args, width, theme)
