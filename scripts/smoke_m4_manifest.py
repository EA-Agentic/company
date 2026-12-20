"""Verify the synthetic multi-file Mission path through production React with isolated SQLite."""
import argparse
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from acceptance_spa import serve
from smoke_workspace_journeys_browser import isolated_environment, loopback_sockets


def check(args, width, theme):
    with tempfile.TemporaryDirectory() as temp:
        violations = []
        root = Path(temp)
        with patch.dict(os.environ, isolated_environment(root), clear=True), loopback_sockets(violations):
            from test_delivery import setup_execution
            from test_m4_manifest import suggest
            from agentic_company import mission_executor, patch_model_worker, patch_snapshot_worker

            client, engine, factory, repo, base, mid, _, folder = setup_execution(root)
            try:
                (folder / "notes.txt").write_text("before")
                assert client.post(f"{base}/{mid}/approve").status_code == 200
                with serve(client.app, args.dist.resolve()) as url, sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=args.chrome, headless=True)
                    page = browser.new_page(viewport={"width": width, "height": 850}, color_scheme=theme)
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.set_default_timeout(10000)
                    page.goto(f"{url}{base.removeprefix('/api')}/{mid}", wait_until="networkidle")
                    paths = page.get_by_label("Patch file path")
                    consent = page.get_by_role("checkbox", name="I agree to send")
                    paths.fill("README.md")
                    consent.check()
                    paths.fill("README.md\nnotes.txt")
                    assert not consent.is_checked()
                    page.get_by_label("Patch instruction").fill("Repair both examples.")
                    consent.check()
                    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/patch-draft")) as result:
                        page.get_by_role("button", name="Ask Agent for a patch").press("Enter")
                    assert result.value.status == 202
                    assert patch_snapshot_worker.process_one(factory, repo)
                    assert patch_model_worker.process_one(factory, "offline", suggest=suggest)
                    submit = page.get_by_role("button", name="Stage reviewed candidate")
                    submit.wait_for()
                    assert submit.is_disabled() and page.locator(".patch-manifest pre").count() == 2
                    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
                    if args.output:
                        args.output.mkdir(parents=True, exist_ok=True)
                        page.evaluate("window.scrollTo(0,0)")
                        page.screenshot(full_page=True, path=args.output / f"manifest-{width}-{theme}.png")
                    page.get_by_role("checkbox", name="I reviewed all 2 changes").press("Space")
                    with page.expect_response(lambda r: r.url.endswith("/patch-draft/accept")) as accepted:
                        submit.press("Enter")
                    assert accepted.value.status == 202
                    assert mission_executor.process_one(factory, repo)
                    page.reload(wait_until="networkidle")
                    page.get_by_text("Verified candidate files", exact=False).click()
                    assert (folder / "notes.txt").read_text() == "before"
                    assert not errors and not violations
                    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
                    browser.close()
            finally:
                client.__exit__(None, None, None)
                engine.dispose()
    print(json.dumps({"width": width, "theme": theme, "files": 2, "source_unchanged": True,
                      "provider": "synthetic", "status": "PASS"}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=Path("apps/web/dist"))
    parser.add_argument("--chrome", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    for width in (320, 390, 1366):
        for theme in ("light", "dark"):
            check(args, width, theme)
