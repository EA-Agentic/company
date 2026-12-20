"""Exercise exact private duplicate review in the production React SPA.

Uses a temporary SQLite database and ordinary API routes, with no paid calls.
Run after building the frontend and installing Playwright and Chromium.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from acceptance_spa import serve
from agentic_company.main import create_app


def run_browser(client, browser, origin, output, width, height, theme):
    case = f"{width}-{theme}"
    wid = client.post("/api/workspaces", json={"name": f"Memory review {case}", "blueprint_id": "blank"}).json()["id"]
    root = f"/api/workspaces/{wid}"
    body = {"kind": "fact", "content": "Synthetic inventory: keep the original reviewed note."}
    notes = [client.post(root + "/memory", json={**body, "request_id": str(uuid4())}).json() for _ in range(2)]
    keep, duplicate = notes
    with browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme,
                             service_workers="block") as context:
        page = context.new_page()
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/") else route.abort())
        page.goto(f"{origin}/workspaces/{wid}/knowledge", wait_until="networkidle")
        page.get_by_role("button", name="Memory", exact=True).press("Enter")
        page.get_by_text("Memory Studio · proposals and relationships", exact=True).press("Enter")
        page.get_by_role("button", name="Load relationship graph", exact=True).press("Enter")
        duplicate_summary = page.get_by_text("Review identical private memories", exact=True)
        duplicate_summary.press("Enter")
        page.locator("label").filter(has_text="Memory to retain").locator("select").select_option(keep["id"])
        page.locator("label").filter(has_text="Duplicate to forget").locator("select").select_option(duplicate["id"])
        preview = page.get_by_role("button", name="Preview exact duplicate", exact=True)
        preview.press("Enter")
        confirm = page.get_by_role("button", name="Forget exact duplicate", exact=True)
        expect(confirm).to_be_disabled()
        checkbox = page.get_by_text("I reviewed these identical memories. Forgetting the duplicate will invalidate references to it.", exact=True)
        checkbox.click()
        expect(confirm).to_be_enabled()
        confirm.scroll_into_view_if_needed()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), case
        frame = duplicate_summary.locator("..")
        assert frame.evaluate("el=>Array.from(el.querySelectorAll('select')).every(s=>s.getBoundingClientRect().right<=el.getBoundingClientRect().right+1)")
        page.screenshot(path=output / f"memory-review-{case}.png")
        current = client.post(root + f"/memory/{keep['id']}/revisions", json={"request_id": str(uuid4()),
            "expected_version": 1, "content": body["content"]})
        assert current.is_success, current.text
        confirm.press("Enter")
        expect(page.get_by_role("alert").filter(has_text="Review the current exact duplicate")).to_be_visible()
        assert len(client.get(root + "/memory").json()["items"]) == 2
        preview.press("Enter")
        expect(confirm).to_be_disabled()
        checkbox.click()
        confirm.press("Enter")
        expect(page.get_by_role("heading", name="Recorded fact · revision 2 of 2")).to_be_visible()
        rows = client.get(root + "/memory").json()["items"]
        assert [row["id"] for row in rows] == [keep["id"]]
        assert client.get(root + f"/memory/{duplicate['id']}").status_code == 404
        assert not errors, errors
        return {"width": width, "height": height, "theme": theme, "status": "PASS",
                "retained_revision": rows[0]["revision"], "stale_confirmation_denied": True,
                "retired_reference_denied": True, "image": f"memory-review-{case}.png"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chrome")
    parser.add_argument("--output", type=Path, required=True)
    opts = parser.parse_args()
    opts.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        app = create_app(f"sqlite:///{Path(tmp) / 'memory.db'}")
        with TestClient(app) as client, serve(app, Path("apps/web/dist").resolve()) as origin, sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=opts.chrome)
            cases = [run_browser(client, browser, origin, opts.output, width, height, theme)
                     for width, height in ((320, 740), (390, 844), (1366, 768)) for theme in ("light", "dark")]
            browser.close()
    (opts.output / "memory-review.json").write_text(json.dumps(cases, indent=2) + "\n")
    print(f"{len(cases)} memory review journeys passed")


if __name__ == "__main__":
    main()
