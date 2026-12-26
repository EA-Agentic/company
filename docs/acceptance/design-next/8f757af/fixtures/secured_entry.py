"""Capture the protected app entry without starting an identity-provider flow."""
import json
from pathlib import Path
import sys
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE

out = Path(sys.argv[1])
origin = "http://127.0.0.1:5173"
rows = []
with sync_playwright() as pw, pw.chromium.launch(executable_path="/usr/bin/google-chrome") as browser:
    for theme in ("light", "dark"):
        page = browser.new_page(viewport={"width":390,"height":844}, color_scheme=theme)
        requests = []
        def guard(route):
            request = route.request
            if (not request.url.startswith(origin + "/") or request.method != "GET"):
                return route.abort()
            path = urlparse(request.url).path
            if path == "/api/auth/session":
                requests.append(path)
                return route.fulfill(json={"mode":"oidc","authenticated":False})
            if path.startswith("/api/"):
                requests.append(path)
                return route.fulfill(status=401, json={"detail":"Sign in to continue"})
            return route.continue_()

        page.route("**/*",guard)
        page.goto(f"{origin}/workspaces/{WORKSPACE}/assistant",wait_until="networkidle")
        expect(page.get_by_role("heading",name="Sign in to Agentic Company")).to_be_visible(timeout=5000)
        expect(page.get_by_role("textbox",name="Message the Assistant")).to_have_count(0)
        assert requests == ["/api/auth/session"], requests
        path = f"synthetic-secured-entry-{theme}-390.png"
        page.screenshot(path=str(out/"screenshots"/path),animations="disabled")
        rows.append({"theme":theme,"viewport":[390,844],"status":"PASS","profile":"intercepted OIDC session read",
                     "protected_reads":0,"sign_in_attempts":0,"artifact":path})
        page.close()
(out/"secured-entry.json").write_text(json.dumps(rows,indent=2)+"\n")
print("2 protected entry fixtures passed")
