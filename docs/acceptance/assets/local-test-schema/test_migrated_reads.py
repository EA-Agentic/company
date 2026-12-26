"""Read-only browser journeys against a disposable migrated, restricted API."""
import os
from pathlib import Path
from runpy import run_path
from shutil import which
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from agentic_company.db import ConversationRow
from agentic_company.main import create_app
from agentic_company.oidc import SecuritySettings
from test_security import grant, secured_client, signing_key, workspace

TASK = "Verify the workshop checklist"
ASSISTANT = "Summarize synthetic workshop notes"
DIST = Path("apps/web/dist").resolve()


@pytest.fixture
def restricted_url(monkeypatch):
    url = os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL")
    if not url:
        pytest.skip("Disposable restricted PostgreSQL API role required")
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    return url


def add_work(client, root, headers=None):
    task = client.post(root + "/manual-tasks", headers=headers, json={
        "request_id": str(uuid4()), "title": TASK, "expected_result": "Save a reviewed checklist.",
        "assign_to_self": True,
    }).raise_for_status().json()
    conversation = client.post(root + "/conversations", headers=headers, json={
        "request_id": str(uuid4()), "title": ASSISTANT,
    }).raise_for_status().json()
    # Seed a saved Assistant thread without requiring an Agent or dispatching a model.
    with client.app.state.security.factory.begin() as session:
        session.get(ConversationRow, conversation["id"]).assistant_mode = True
    return task["id"], conversation["id"]


def test_restricted_migrated_home_task_list_and_assistant(restricted_url):
    assert (DIST / "index.html").is_file(), "Build the production frontend first"
    serve = run_path("docs/acceptance/assets/contract-clarification/browser.py")["serve"]
    app = create_app(restricted_url, security_settings=SecuritySettings(mode="local"))
    with TestClient(app) as client:
        empty, populated = [
            client.post("/api/workspaces", json={"name": name, "blueprint_id": "blank"})
            .raise_for_status().json()["id"]
            for name in ("Empty workshop fixture", "Populated workshop fixture")
        ]
        add_work(client, f"/api/workspaces/{populated}")
        with serve(app, DIST) as origin, sync_playwright() as playwright:
            chrome = which("google-chrome") or playwright.chromium.executable_path
            with playwright.chromium.launch(executable_path=chrome) as browser:
                for width in (1366, 390):
                    page = browser.new_page(viewport={"width": width, "height": 900}, service_workers="block")
                    failures, writes = [], []

                    def read_only(route):
                        request = route.request
                        if request.method not in {"GET", "HEAD"}:
                            writes.append(request.method)
                            route.abort()
                        elif request.url.startswith(origin + "/"):
                            route.continue_()
                        else:
                            route.abort()

                    page.route("**/*", read_only)
                    page.on("response", lambda response: failures.append(response.status)
                            if response.url.startswith(origin + "/api/") and response.status >= 500 else None)
                    for wid, filled in ((empty, False), (populated, True)):
                        base = f"{origin}/workspaces/{wid}"
                        page.goto(base + "/overview")
                        expect(page.get_by_role("heading", name="Work in focus")).to_be_visible()
                        next_work = page.get_by_role("region", name="Your open tasks")
                        expect(next_work.get_by_text(TASK if filled else "No open tasks are assigned to you.",
                                                     exact=True)).to_be_visible()
                        page.get_by_role("link", name="View all work").click()
                        expect(page.get_by_text(TASK if filled else "No tasks yet", exact=True).first).to_be_visible()
                        page.goto(base + "/assistant")
                        expect(page.get_by_text("What would you like to get done?", exact=True)).to_be_visible()
                        history = page.get_by_role("button", name="History", exact=True)
                        title = page.get_by_text(ASSISTANT if filled else "Your conversations will appear here.",
                                                 exact=True).first
                        if history.is_visible() and not title.is_visible():
                            history.click()
                        expect(title).to_be_visible()
                        expect(page.get_by_text("Request failed (500). No automatic retry was made.")).to_have_count(0)
                    assert not failures and not writes
                    page.close()


def test_restricted_migrated_reads_follow_workspace_and_conversation_authority(restricted_url, signing_key):
    with secured_client(restricted_url, signing_key) as (client, _, token, _):
        wid = workspace(client, token, "Shared synthetic workspace")
        other = workspace(client, token, "Separate synthetic workspace")
        owner = {"Authorization": "Bearer " + token()}
        viewer = {"Authorization": "Bearer " + token("fixture-reader")}
        root, other_root = (f"/api/workspaces/{key}" for key in (wid, other))
        grant(client, token, wid, "fixture-reader", "viewer")
        task, conversation = add_work(client, root, owner)

        for path in ("/work-inbox?include_summary=true", "/work-inbox", "/manual-tasks"):
            result = client.get(root + path, headers=viewer).raise_for_status().json()
            assert [row["id"] for row in result["items"]] == [task]
            assert client.get(other_root + path, headers=viewer).status_code == 403
        assistant = "/conversations?assistant=true"
        assert client.get(root + assistant, headers=viewer).raise_for_status().json()["items"] == []
        assert client.get(root + assistant, headers=owner).raise_for_status().json()["items"][0]["id"] == conversation
        assert client.get(other_root + assistant, headers=viewer).status_code == 403
        assert client.get(root + f"/conversations/{conversation}", headers=viewer).status_code == 404
        assert client.get(other_root + f"/conversations/{conversation}", headers=owner).status_code == 404
        assert client.post(root + "/manual-tasks", headers=viewer, json={
            "request_id": str(uuid4()), "title": "Denied synthetic work",
            "expected_result": "A viewer cannot create work.",
        }).status_code == 403
