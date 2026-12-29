"""Loopback Mission ownership, plan and pinned native delivery browser checks."""
import argparse
import json
from functools import partial
from hashlib import sha256
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlparse
from uuid import UUID

from playwright.sync_api import expect, sync_playwright
from smoke_task_document_browser import (CONTENT, DIGEST, DOC, DOCS, MISSION_KEY, PREFIX,
                                         Preview, SIZE, TURN)
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import MISSION, TASK, install

OTHER = "ef49a326-9ec8-49ef-a6af-1c4bcfede183"
ARTIFACT = "e0b98ef3-51f7-451a-b716-03e39125fe5d"


def run(browser, url, width, height, theme, output):
    page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=theme)
    page.set_default_timeout(6000)
    errors, writes = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    data = recovery_records()
    mission = data["missions"][0]
    plan = mission["plan_sha256"]
    mission.update(state="proposed")
    mission["proposal"]["open_questions"] = ["Which release?"]
    data[MISSION_KEY+"/questions"] = {"plan_sha256": plan, "questions": [
        {"index": 0, "question": "Which release?", "revisions": []}]}
    data["capabilities"]["operations"] = [
        {"method": "POST", "route": "/api/workspaces/{wid}/missions/{mid}/" + action}
        for action in ("approve", "documents/{did}/reviews")]
    data[MISSION_KEY+"/tasks/"+TASK+"/native-run"] = None
    data[MISSION_KEY+"/tasks/"+TASK+"/interactions"] = []
    data["work-inbox/"+TASK+"/tags"] = {"tags": []}
    item = dict(id=DOC, workspace_id=WORKSPACE, mission_id=MISSION, task_id=TASK, turn_id=TURN,
                filename="results.md", title="Mixed direction · " + "\u0645\u0633\u062a\u0646\u062f" * 22, revision=1,
                artifact_id=ARTIFACT, content_sha256=DIGEST, size_bytes=SIZE, media_type="text/markdown",
                availability="available", review_version=0, visibility="workspace", latest_review=None)
    other = dict(item, id=OTHER, revision=2, media_type="application/octet-stream",
                 content_sha256=sha256(b"other").hexdigest(), size_bytes=5, artifact_id=None)
    data[DOCS]["items"] = [other, item]
    data[DOCS+"/"+DOC] = item
    data[DOCS+"/"+OTHER] = other
    preview = dict(output_id=DOC, revision=1, size_bytes=SIZE, sha256=DIGEST,
                   media_type="text/markdown", content=CONTENT)
    failures = {}
    unexpected = install(page, WORKSPACE, records=data, http_errors=failures)
    artifact = "artifacts/"+ARTIFACT+"/content"

    def handle(route):
        req = route.request
        parsed = urlparse(req.url)
        path = parsed.path.removeprefix(PREFIX)
        if path == DOCS+"/"+DOC+"/preview" and req.method == "GET":
            assert parse_qs(parsed.query) == {"revision": ["1"], "sha256": [DIGEST]}
            route.fulfill(json=preview)
        elif path == artifact and req.method == "GET" and artifact not in failures:
            route.fulfill(body=CONTENT, content_type="text/markdown")
        elif path == MISSION_KEY+"/approve" and req.method == "POST":
            assert req.post_data_json == {"expected_plan_sha256": plan}
            mission.update(state="approved")
            writes.append("approve")
            route.fulfill(json={"mission_id": MISSION, "plan_sha256": plan})
        elif path == DOCS+"/"+DOC+"/reviews" and req.method == "POST":
            body = req.post_data_json
            UUID(body.pop("request_id"))
            assert body == dict(expected_revision=1, expected_sha256=DIGEST, expected_review_version=0,
                                decision="request_changes", feedback="Check the notes")
            writes.append("review")
            item.update(rework=dict(output_id=DOC, revision=1, content_sha256=DIGEST, review_version=1,
                                    reviewer="Reviewer", unresolved_criteria=["Check the notes"]))
            item.update(review_version=1, latest_review=dict(decision="request_changes",
                                                           feedback="Check the notes", review_version=1))
            route.fulfill(status=201, json={"id": "493abff6-cd9d-4c28-ad86-18efc6426262", **item["latest_review"]})
        else:
            route.fallback()

    page.route("**/api/**", handle)
    base = url+"/workspaces/"+WORKSPACE+"/"
    direct = base+MISSION_KEY

    def capture(name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), name
        page.screenshot(path=output / f"{width}-{theme}-{name}.png")

    page.goto(direct+"?review=plan&revision="+"b"*64)
    approve = page.get_by_role("button", name="Approve this plan")
    expect(approve).to_be_disabled()
    expect(page.get_by_label("Clarification 1")).to_be_visible()
    mission.update(state="revision_failed", error_code="REVISION_FAILED")
    page.reload()
    expect(page.get_by_text("Previous plan (revision pending or failed)")).to_be_visible()
    expect(approve).to_have_count(0)
    capture("blocked")
    mission.update(state="proposed", error_code=None)
    mission["proposal"]["open_questions"] = []
    page.goto(base+"missions")
    page.locator('.mission-open[href$="/'+MISSION+'"]').click()
    expect(approve).to_be_enabled()
    capture("plan")
    approve.click()
    overview = page.locator(".mission-ownership")
    expect(overview).to_contain_text("Independent QA")
    overview.locator("a").first.click()
    expect(page).to_have_url(direct+"/tasks/"+TASK)
    page.get_by_role("link", name="Mission plan & all Tasks").click()
    expect(page).to_have_url(direct+"#tasks-"+MISSION)
    expect(page.locator("#tasks-"+MISSION)).to_be_focused()
    page.locator(".document-row").first.click()
    expect(page.get_by_text("No inline preview", exact=False)).to_be_visible()
    inspect = page.get_by_role("button", name="Inspect exact content")
    expect(inspect).to_have_count(0)
    data[DOCS+"/"+DOC] = dict(item, review_version=3)
    page.locator(".document-row").last.click()
    expect(page.get_by_text("Document revision changed.", exact=False)).to_be_visible()
    expect(inspect).to_have_count(0)
    data[DOCS+"/"+DOC] = item
    page.get_by_role("button", name="Refresh documents").click()
    page.locator(".document-row").last.click()
    preview.update(content=CONTENT+"!")
    inspect.click()
    expect(page.get_by_text("Preview does not match", exact=False)).to_be_visible()
    preview.update(content=CONTENT)
    page.get_by_role("link", name="Open revision 1 directly").click()
    page.get_by_role("link", name="Open related Task").click()
    expect(page).to_have_url(direct+"/tasks/"+TASK+"?document="+DOC+"#documents-"+TASK)
    expect(page.locator(".document-detail")).to_contain_text("revision 1")
    page.get_by_role("link", name="Mission document").click()
    expect(page).to_have_url(direct+"?document="+DOC+"#documents-"+MISSION)
    inspect.click()
    content = page.locator(".document-detail .document-content")
    expect(content).to_have_text(CONTENT)
    expect(content.locator("[data-document-format]")).to_have_count(0)
    content.focus()
    capture("review")
    download = page.get_by_role("button", name="Download exact file", exact=False)
    with page.expect_download() as downloaded:
        download.click()
    assert downloaded.value.path().read_bytes() == CONTENT.encode()
    page.locator(".document-detail select").select_option("request_changes")
    record = page.get_by_role("button", name="Record exact decision")
    expect(record).to_be_disabled()
    page.get_by_label("Review feedback").fill("Check item\n"*13)
    expect(record).to_be_disabled()
    page.get_by_label("Review feedback").fill("Check the notes")
    page.get_by_role("button", name="Record exact decision").click()
    expect(page.get_by_role("region", name="Requested changes")).to_contain_text("Check the notes")
    inspect.click()
    expect(content).to_be_visible()
    failures[artifact] = 403
    download.click()
    expect(page.get_by_text("Download unavailable", exact=False)).to_be_visible()
    expect(content).to_have_count(0)
    expect(download).to_have_count(0)
    data["capabilities"].update(edit=False, review=False, role="viewer", operations=[])
    item.update(availability="unavailable", unavailable_reason="source_revoked")
    page.reload()
    expect(page.locator(".document-detail")).to_contain_text("source revoked")
    expect(inspect).to_have_count(0)
    expect(page.locator(".document-detail form")).to_have_count(0)
    capture("revoked")
    mission.update(state="execution_failed", error_code="EXECUTION_FAILED")
    data[MISSION_KEY+"/execution"] = dict(id="fixture", state="failed", file_path="notes.md",
                                         error_code="EXECUTION_FAILED", replacement_sha256="d"*64)
    data[MISSION_KEY+"/tasks"][0].update(state="pending", owner_agent_id=None, work_readiness=None,
                                         owner_issue=dict(code="missing_capability", required_capabilities=["coding"]))
    data[DOCS]["items"] = []
    page.goto(direct)
    expect(overview).to_contain_text("Needs coding agent")
    expect(page.locator(".mission-evidence")).to_contain_text("Execution error: EXECUTION_FAILED")
    expect(page.locator(".mission-documents")).to_contain_text("No document records")
    capture("execution-failed")
    # An archived workspace remains read-only even with retained operator capabilities.
    data["capabilities"].update(edit=True, review=True, manage=True, role="operator")
    mission.update(state="approved", error_code=None)
    item.update(availability="available", unavailable_reason=None)
    data[DOCS]["items"] = [item]
    page.route("**/api/workspaces", lambda route: route.fulfill(json=[
        dict(id=WORKSPACE, name="Archived test", blueprint_id="fixture-company",
             created_at="2026-01-01T00:00:00Z", archived_at="2026-02-01T00:00:00Z")]))
    page.goto(direct+"?document="+DOC+"#documents-"+MISSION)
    expect(page.get_by_text("Archived workspace.", exact=False).first).to_be_visible()
    inspect.click()
    expect(content).to_have_text(CONTENT)
    expect(page.locator(".document-detail form")).to_have_count(0)
    expect(page.locator(".document-create")).to_have_count(0)
    capture("archived")
    assert not errors and not unexpected, (errors, unexpected)
    assert writes == ["approve", "review"]
    page.close()
    return dict(width=width, height=height, theme=theme, writes=writes, status="PASS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--chrome", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not (args.dist / "index.html").is_file() or not args.chrome.is_file():
        parser.error("Provide the production Web build and installed Chromium executable")
    args.output.mkdir(parents=True, exist_ok=True)
    handler = partial(Preview, directory=str(args.dist.resolve()))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base_url = f"http://127.0.0.1:{server.server_port}"
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=args.chrome, headless=True,
                                                       args=["--no-sandbox"])
                results = [run(browser, base_url, width, height, theme, args.output)
                           for width, height in ((1366, 768), (390, 844), (320, 740)) for theme in ("light", "dark")]
                report = {"browser": browser.version, "cases": results}
                (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
