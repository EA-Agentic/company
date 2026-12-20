"""Synthetic AUTO-06 UI evidence with a disposable API and deterministic worker."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from acceptance_spa import serve
from smoke_workspace_journeys_browser import isolated_environment, loopback_sockets


def check(browser, client, origin, database, out, width, height, theme):
    from test_m4_recovery import dispatch, seed_schedule, tick

    wid, rid, model_id = seed_schedule(client)
    with patch.dict(os.environ, AGENTIC_COMPANY_ROUTINE_SCHEDULER_ENABLED="true"):
        assert tick(client, wid, rid)
        assert not tick(client, wid, rid)
    dispatch(database, model_id)
    path = f"/api/workspaces/{wid}/routines/{rid}/occurrences"
    occurrence, = client.get(path).json()["items"]
    receipt = occurrence["admission"]
    assert receipt["state"] == "completed" and receipt["settlement_state"] == "settled"
    assert receipt["recorded_response_sha256"] == hashlib.sha256(b"A recorded answer").hexdigest()
    context = browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme,
                                  reduced_motion="reduce")
    page = context.new_page()
    errors, writes = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: writes.append((request.method, request.url))
            if request.method not in ("GET", "HEAD") else None)
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/")
               else route.abort())
    entry = f"/workspaces/{wid}/goals"
    page.goto(origin + entry)
    panel = page.locator(".routine-panel")
    panel.get_by_role("button", name="Inspect", exact=True).press("Enter")
    expect(panel).to_contain_text("The operator has disabled automatic scheduling")
    expect(panel).to_contain_text(receipt["recorded_response_sha256"])
    expect(panel.get_by_role("link", name="Inspect recorded native Run")).to_have_attribute(
        "href", f"/workspaces/{wid}/conversations/{receipt['conversation_id']}")
    panel.get_by_role("button", name="Inspect exact output").press("Enter")
    expect(panel.get_by_text("A recorded answer", exact=True)).to_be_visible()
    share = panel.get_by_role("button", name="Share exact output for review")
    expect(share).to_be_disabled()
    panel.get_by_label("Share this exact response").check()
    share.press("Enter")
    consent = panel.get_by_label("Confirm publication")
    expect(consent).to_be_visible()
    expect(consent).not_to_be_checked()
    expect(panel).to_contain_text("Local confirmation is not independent review")
    panel.get_by_text("A recorded answer", exact=True).scroll_into_view_if_needed()
    image = out / f"{width}-{theme}.png"
    page.screenshot(path=image)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    panel.get_by_label("Output decision note").fill("Synthetic local confirmation only")
    consent.check()
    panel.get_by_role("button", name="Accept and publish exact output").press("Enter")
    link = panel.get_by_role("link", name="Download published output")
    expect(link).to_be_visible()
    output = f"{path}/{occurrence['id']}/output"
    published = client.get(output).json()
    assert published["state"] == "accepted" and published["review_authority"] == "local_confirmation"
    download = f"/api/workspaces/{wid}/artifacts/{published['artifact_id']}/content"
    expect(link).to_have_attribute("href", download)
    assert client.get(download).content == b"A recorded answer"
    assert writes == [("POST", origin + output + suffix) for suffix in ("/prepare", "/decision")], writes
    assert client.get(path).json()["items"] == [occurrence]
    assert not errors, errors
    context.close()
    return dict(width=width, height=height, theme=theme, route=entry, workspace=wid, routine=rid,
                run_id=receipt["run_id"], status="PASS", provider="deterministic", live_calls=0,
                review="local_confirmation", screenshot_sha256=hashlib.sha256(image.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome")
    parser.add_argument("--dist", type=Path, default=Path("apps/web/dist"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    violations = []
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        key = root / "provider.key"
        key.write_bytes(Fernet.generate_key())
        key.chmod(0o600)
        with patch.dict(os.environ, isolated_environment(root), clear=True), loopback_sockets(violations):
            from agentic_company.main import create_app
            database = os.environ["DATABASE_URL"]
            app = create_app(database)
            with TestClient(app) as client, serve(app, args.dist.resolve()) as origin, sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=args.chrome)
                cases = [check(browser, client, origin, database, args.output, w, h, theme)
                         for w, h in [(320, 740), (390, 844), (1366, 768)] for theme in ("light", "dark")]
                browser.close()
    assert not violations, violations
    (args.output / "report.json").write_text(json.dumps(cases, indent=2) + "\n")
    print("Native routine output scenarios passed", len(cases))


if __name__ == "__main__":
    main()
