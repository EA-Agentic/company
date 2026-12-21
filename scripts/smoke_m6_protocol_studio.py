"""Render Protocol Studio against a disposable real API and built frontend.

Run after npm run build in apps/web, with API dependencies and Playwright installed:
PYTHONPATH=apps/api python scripts/smoke_m6_protocol_studio.py [--chrome /path/to/chromium]
This is a local rendered regression, not external protocol conformance.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import tempfile
from threading import Thread
import time
from urllib.request import build_opener, ProxyHandler, Request

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SENTINEL = "DO_NOT_EXPOSE_M6_SYNTHETIC_CONFIG"


def check(dist, chrome, screenshots):
    # This executable always creates a fresh local fixture. Never reuse
    # operator DB URLs, OIDC configuration, secrets or approved endpoints.
    for key in list(os.environ):
        if key.startswith("AGENTIC_") or key == "DATABASE_URL":
            del os.environ[key]
    os.environ.update(AGENTIC_COMPANY_SECURITY_MODE="local",
                      AGENTIC_COMPANY_DB_BOOTSTRAP="true",
                      AGENTIC_COMPANY_A2A_PUBLICATIONS=SENTINEL)
    with tempfile.TemporaryDirectory(prefix="m6-protocol-studio-") as temp:
        old_cwd = Path.cwd()
        try:
            os.chdir(temp)
            import uvicorn
            from fastapi.responses import FileResponse
            from fastapi.staticfiles import StaticFiles
            from agentic_company.main import create_app

            app = create_app(f"sqlite:///{temp}/fixture.db")
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="fixture-assets")

            @app.get("/{path:path}")
            def fallback(path: str):
                candidate = (dist / path).resolve()
                return FileResponse(candidate if candidate.is_relative_to(dist) and candidate.is_file()
                                    else dist / "index.html")

            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                base = f"http://127.0.0.1:{sock.getsockname()[1]}"
                server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
                thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
                thread.start()
                try:
                    deadline = time.monotonic() + 15
                    while not server.started and thread.is_alive() and time.monotonic() < deadline:
                        time.sleep(0.05)
                    assert server.started, "Local API fixture startup failed"
                    opener = build_opener(ProxyHandler({}))
                    body = json.dumps({"name": "Protocol smoke fixture", "blueprint_id": "blank"}).encode()
                    with opener.open(Request(base + "/api/workspaces", body,
                                             {"Content-Type": "application/json"}), timeout=10) as response:
                        wid = json.load(response)["id"]
                    with sync_playwright() as p:
                        browser = p.chromium.launch(executable_path=chrome, headless=True)
                        try:
                            for width, height, theme in [(1366, 1000, "light"), (390, 900, "dark"),
                                                         (320, 800, "light")]:
                                ctx = browser.new_context(viewport={"width": width, "height": height},
                                                          color_scheme=theme, service_workers="block")
                                try:
                                    # No third-party HTTP requests or fixture data exfiltration.
                                    ctx.route("**/*", lambda route: route.continue_()
                                              if route.request.url.startswith(base + "/") else route.abort())
                                    page = ctx.new_page()
                                    errors = []
                                    page.on("pageerror", lambda error: errors.append(str(error)))
                                    page.goto(f"{base}/workspaces/{wid}/settings", wait_until="networkidle")
                                    page.get_by_text("MCP servers", exact=True).click()
                                    studio = page.get_by_role("region", name="Protocol Studio")
                                    expect(studio.get_by_text("Configuration: invalid configuration",
                                                              exact=True)).to_be_visible()
                                    expect(studio.get_by_text(
                                        "Quarantined A2A peer observations: 0. Native completion remains unverified.",
                                        exact=True)).to_be_visible()
                                    assert SENTINEL not in studio.inner_text()
                                    expect(studio.get_by_role("button", name="Preview eligibility")).to_be_disabled()
                                    assert studio.evaluate("(el) => el.scrollWidth <= el.clientWidth + 1")
                                    assert not errors, errors
                                    if screenshots is not None:
                                        studio.scroll_into_view_if_needed()
                                        studio.screenshot(path=screenshots / f"studio-{width}-{theme}.png")
                                    print(f"Protocol Studio {width} {theme}: PASS")
                                finally:
                                    ctx.close()
                        finally:
                            browser.close()
                finally:
                    server.should_exit = True
                    thread.join(timeout=20)
                    assert not thread.is_alive(), "Local API fixture did not stop"
        finally:
            os.chdir(old_cwd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "apps/web/dist")
    parser.add_argument("--chrome", help="Installed Chromium executable (default: Playwright Chromium)")
    parser.add_argument("--screenshots", type=Path, help="Optional directory for synthetic screenshots")
    args = parser.parse_args()
    dist = args.dist.resolve()
    if not (dist / "index.html").is_file() or not (dist / "assets").is_dir():
        parser.error("Build apps/web before running this check")
    screenshots = args.screenshots.resolve() if args.screenshots else None
    if screenshots is not None:
        screenshots.mkdir(parents=True, exist_ok=True)
    check(dist, args.chrome, screenshots)
