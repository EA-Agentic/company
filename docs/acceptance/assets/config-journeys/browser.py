"""Exercise the existing native configuration journeys on real disposable APIs."""
from pathlib import Path
from runpy import run_path
import tempfile
import os
from unittest.mock import patch
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.responses import FileResponse
from playwright.sync_api import sync_playwright
from test_config_runtime_activation import checked, published
from test_security import secured_client, workspace
from test_skills import MANIFEST, close, evaluate, propose, start

serve_spa = run_path("docs/acceptance/assets/contract-clarification/browser.py")["serve"]


def serve(app, dist):
    @app.get("/agentic-company.svg", include_in_schema=False)
    def brand_mark():
        return FileResponse(dist / "agentic-company.svg", media_type="image/svg+xml")

    return serve_spa(app, dist)


assets = Path(os.environ.get("CONFIG_JOURNEY_CAPTURE_DIR", Path(__file__).resolve().parent))
assets.mkdir(parents=True, exist_ok=True)


def capture(page, label, width, focus):
    focus.evaluate("element => element.scrollIntoView({block: 'center'})")
    assert page.locator("img").evaluate_all("images => images.every(img => img.naturalWidth > 0)"), label
    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth"), label
    page.screenshot(path=str(assets / f"{label}-{width}.jpg"), type="jpeg", quality=73)


def open_workspace(page, url, wid):
    page.goto(f"{url}/workspaces/{wid}/settings")
    page.get_by_text("Native configuration version control", exact=True).click()


def inspect_change(page, name):
    item = page.get_by_role("listitem").filter(has_text=name).filter(
        has=page.get_by_role("button", name="Inspect exact candidate"))
    item.get_by_role("button").click()


def allowed(directory, browser, width):
    client, _, wid, skills = start(directory)
    root = f"/api/workspaces/{wid}"
    repo = root + "/version-control"

    def post(path, **body):
        return checked(client.post(repo + path, json={"request_id": str(uuid4()), **body}))

    try:
        post("/initialize")
        with serve(client.app, Path("apps/web/dist").resolve()) as url:
            page = browser.new_page(viewport={"width": width, "height": 844})
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            open_workspace(page, url, wid)
            page.get_by_text("No versioned resources yet.", exact=False).wait_for()
            page.get_by_text("No change requests recorded.", exact=True).wait_for()
            page.get_by_role("button", name="Load releases").click()
            empty = page.get_by_text("No reviewed releases yet.", exact=True)
            empty.wait_for()
            capture(page, "empty", width, empty)
            first = checked(propose(client, skills))
            checked(evaluate(client, skills, first))
            reviewer = checked(client.post(root + "/organization/agents", json={
                "name": "Review specialist", "role": "Reviewer", "skills": [first["slug"]]}))
            revision = checked(client.get(root + f"/organization/agents/{reviewer['id']}/revisions/1"))
            fields = ("schema_version", "resource_kind", "workspace_id", "resource_id", "revision_number",
                      "revision_id", "content_sha256")
            release = published(client, repo, wid, "reviewed-baseline", [first], [{k:revision[k] for k in fields}])
            main = next(b for b in checked(client.get(repo + "/branches"))["items"] if b["name"] == "main")
            post("/branches", name="candidate", source="main", expected_source_generation=main["generation"],
                 expected_source_head=main["head_commit_id"])
            second = checked(propose(client, skills, {**MANIFEST, "instructions": MANIFEST["instructions"] +
                                                       " Compare the two revisions."}, 1))
            checked(evaluate(client, skills, second))
            ref = {"schema_version": 1, "workspace_id": wid, "resource_kind": "skill", "resource_id": second["slug"],
                   "revision_id": second["id"], "revision_number": 2, "content_sha256": second["content_sha256"]}
            change_event = post("/branches/candidate/commits", entries=[ref], expected_generation=1,
                                expected_head=main["head_commit_id"], message="Compare revised policy")
            preview = checked(client.get(repo + "/merge-preview", params={"source": "candidate", "target": "main"}))
            change = post("/changes", source="candidate", target="main",
                          expected_preview_sha256=preview["preview_sha256"], reason="Review the updated policy")
            page.get_by_role("button", name="Refresh (discard draft)").click()
            inspect_change(page, "candidate → main")
            no_run = page.get_by_text("No evaluation has run for this exact candidate.", exact=True)
            no_run.wait_for()
            capture(page, "review", width, no_run)
            evals = root + "/evaluation"
            suite = checked(client.post(evals + "/suites", json={"request_id": str(uuid4()), "name": "review-policy",
                "expected_latest_version": 0, "definition": {"mode": "isolated_preview", "optional_cases": [],
                "required_external": [], "cohort_percent": 100, "max_checks": 24}}))
            checked(client.post(evals + "/suites/" + suite["id"] + "/review", json={"request_id": str(uuid4()),
                "definition_sha256": suite["definition_sha256"], "decision": "accepted", "note": "Reviewed policy suite"}))
            page.get_by_role("button", name="Refresh evaluation").click()
            page.get_by_role("button", name="Evaluate exact candidate").click()
            recorded = page.get_by_role("heading", name="Recorded evaluation")
            recorded.wait_for()
            assert page.get_by_role("region", name="Evaluation receipt").get_by_role("table").get_by_text(
                "Passed", exact=True).count() > 0
            capture(page, "pipeline", width, recorded)
            post("/branches/candidate/commits", entries=[], expected_generation=change_event["generation"],
                 expected_head=change_event["head_commit_id"], message="Withdraw the previous candidate")
            assert checked(client.get(repo + "/changes/" + change["id"]))["stale"]
            page.get_by_role("button", name="Refresh (discard draft)").click()
            inspect_change(page, "candidate → main")
            stale = page.get_by_text("The source or target moved.", exact=False)
            stale.wait_for()
            assert not page.get_by_role("button", name="Approve exact candidate").count()
            capture(page, "stale", width, stale)
            page.get_by_role("button", name="Load releases").click()
            page.get_by_role("button", name="Inspect release").click()
            page.get_by_text(release["manifest_sha256"], exact=True).wait_for()
            contents = page.get_by_text("Inspect release contents (2 resources)", exact=True)
            contents.press("Enter")
            panel = contents.locator("..")
            assert release["manifest"]["commit_sha256"] in panel.inner_text()
            assert f"Requires skill {first['slug']} v1" in panel.inner_text()
            assert first["content_sha256"] in panel.inner_text()
            capture(page, "release", width, page.get_by_role("button", name="Read current selection"))
            agent = checked(client.post(root + "/organization/agents", json={"name": "Configuration specialist",
                                                                             "role": "Reader"}))
            checked(client.put(root + "/organization/agents/" + agent["id"],
                               json={"expected_version": 1, "role": "Reviewer"}))
            page.goto(f"{url}/workspaces/{wid}/team/agents/{agent['id']}")
            page.get_by_role("button", name="History", exact=True).click()
            page.get_by_label("From revision").select_option(label="v1")
            page.get_by_label("To revision").select_option(label="v2")
            page.get_by_role("button", name="Compare exact versions").press("Enter")
            diff = page.get_by_role("heading", name="v1 to v2")
            diff.wait_for()
            assert "Reviewer" in page.get_by_role("region", name="Exact revision comparison").inner_text()
            capture(page, "agent-diff", width, diff)
            assert not errors, errors
            page.close()
            print(f"PASS {width}px empty, candidate review, evaluated pipeline, stale, release, Agent diff", flush=True)
    finally:
        close(client)


def forbidden(directory, browser, width):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with patch.dict(os.environ, {"AGENTIC_COMPANY_DB_BOOTSTRAP": "false"}), \
            secured_client(f"sqlite:///{directory}/identity.sqlite", key, bootstrap=True) as (client, app, token, _):
        wid = workspace(client, token, name="Restricted configuration")
        header = {"Authorization": "Bearer " + token("outsider")}
        # An authorized API operator seeded this fixture. The second subject has no membership.
        assert client.get(f"/api/workspaces/{wid}/version-control/branches", headers=header).status_code in (403, 404)
        # Serve the SPA separately, as the real web server does. Every API request
        # still enters the original application with its complete OIDC middleware.
        class ApiProxy:
            def __init__(self, app, backend):
                self.web, self.backend = app, backend

            async def __call__(self, scope, receive, send):
                target = self.backend if scope.get("path", "").startswith("/api/") else self.web
                await target(scope, receive, send)

        frontend = FastAPI()
        frontend.add_middleware(ApiProxy, backend=app)
        with serve(frontend, Path("apps/web/dist").resolve()) as url:
            page = browser.new_page(extra_http_headers=header, viewport={"width": width, "height": 844})
            page.goto(f"{url}/workspaces/{wid}/settings")
            hidden = page.get_by_role("heading", name="Workspace unavailable")
            hidden.wait_for()
            assert "Restricted configuration" not in page.locator("body").inner_text()
            assert not page.get_by_role("button", name="Load releases").count()
            capture(page, "forbidden", width, hidden)
            page.close()
            print(f"PASS {width}px non-member: denied API and unavailable route", flush=True)


if __name__ == "__main__":
    with sync_playwright() as pw, pw.chromium.launch(executable_path=os.environ.get("CHROME_EXECUTABLE")) as browser:
        for width in (390, 1280):
            with tempfile.TemporaryDirectory() as directory:
                allowed(Path(directory), browser, width)
                forbidden(directory, browser, width)
