"""Check whether the shell exposes obsolete identity and workspace labels after session replacement."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

out = Path(sys.argv[1])
auth = runpy.run_path(str(Path(__file__).with_name("authority.py")))
Actor, BASE, fence, refresh, no_previous_private = (
    auth[k] for k in ("Actor", "BASE", "fence", "refresh", "no_previous_private")
)
scratch = out / "oidc"
fixture = json.loads((scratch / "fixture-private.json").read_text())
secondary = fixture["workspaces"]["secondary"]
other = fixture["people"]["other"]
key = subprocess.check_output(["openssl", "x509", "-in", str(scratch / "tls.crt"), "-pubkey", "-noout"])
pin = b64encode(sha256(subprocess.check_output(["openssl", "pkey", "-pubin", "-outform", "DER"], input=key)).digest()).decode()
results = []
with sync_playwright() as pw, pw.chromium.launch(
    executable_path="/usr/bin/google-chrome", chromium_sandbox=True,
    args=["--no-proxy-server","--disable-background-networking","--ignore-certificate-errors-spki-list="+pin]
) as browser:
    for theme in ("light","dark"):
        with browser.new_context(viewport={"width":1366,"height":768}, color_scheme=theme) as context:
            a = Actor(context,fixture,scratch)
            row = {"theme":theme}
            try:
                a.sql("DELETE FROM security_workspace_members WHERE workspace_id=? AND principal_id=?", (secondary,other))
                a.open()
                a.draft()
                sidebar = a.page.locator(".workspace-sidebar")
                switcher = sidebar.get_by_role("button", name="Switch workspace, current:", exact=False)
                account = sidebar.locator(".workspace-sidebar-account")
                expect(account).to_contain_text("Synthetic editor")
                a.cookie("other")
                reply = fence(a.page, "**/api/auth/session", lambda: refresh(a.page))
                assert reply.ok and reply.json()["identity_id"] == other
                expect(a.page.get_by_text("Session changed. Reload the workspace to continue.",exact=True)).to_be_visible()
                no_previous_private(a)
                unauthorized = context.request.get(f"{BASE}/api/workspaces/{secondary}/capabilities", ignore_https_errors=True)
                assert unauthorized.status in (403,404)
                row["secondary_workspace_read_denied"] = unauthorized.status
                row["prior_assistant_private_dom_and_ax_absent"] = True
                row["prior_account_label_visible"] = account.get_by_text("Synthetic editor",exact=True).is_visible()
                switcher.press("Enter")
                query = a.page.get_by_role("searchbox",name="Find a workspace")
                expect(query).to_be_visible()
                query.fill("P07 Second Workshop")
                target=a.page.get_by_role("link",name="P07 Second Workshop",exact=True)
                nodes=context.new_cdp_session(a.page).send("Accessibility.getFullAXTree")["nodes"]
                row["prior_exclusive_workspace_label_in_ax"] = any(
                    not node["ignored"] and node.get("name",{}).get("value")=="P07 Second Workshop" for node in nodes
                )
                row["prior_exclusive_workspace_label_visible"] = target.is_visible()
                pic=out/f"identity-shell-{theme}.png"
                a.page.screenshot(path=pic,animations="disabled")
                row["screenshot"]=pic.name
                row["screenshot_sha256"]=sha256(pic.read_bytes()).hexdigest()
                a.page.reload(wait_until="domcontentloaded")
                expect(account).to_contain_text("Synthetic other")
                switcher.press("Enter")
                expect(query).to_be_visible()
                query.fill("P07 Second Workshop")
                expect(target).to_have_count(0)
                row["explicit_reload_cleared_prior_shell"] = True
                row["status"] = "FAIL" if any(row[key] for key in ("prior_account_label_visible",
                    "prior_exclusive_workspace_label_in_ax","prior_exclusive_workspace_label_visible")) else "PASS"
                assert not a.writes
            except Exception as error:
                row.update(status="FAIL",error=f"{type(error).__name__}: {str(error).splitlines()[0] or 'Assertion failed'}")
            finally:
                a.sql("INSERT OR REPLACE INTO security_workspace_members (workspace_id,principal_id,subject,role) VALUES (?,?,?,?)",
                      (secondary,other,"p07-other","editor"))
                results.append(row)
                (out/"shell-scope.json").write_text(json.dumps(results,indent=2)+"\n")
sys.exit(any(row["status"]!="PASS" for row in results))
