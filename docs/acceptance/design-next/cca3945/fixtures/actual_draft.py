"""Check an unsent draft against the isolated Local API and its synthetic thread."""
import argparse
import json
from pathlib import Path
import sys
from urllib.request import build_opener, ProxyHandler

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--port",type=int,required=True,choices=(5193,5198))
parser.add_argument("--output",type=Path,required=True)
args = parser.parse_args()
base = f"http://127.0.0.1:{args.port}"
http = build_opener(ProxyHandler({}))


def read(path):
    with http.open(base+path,timeout=5) as reply:
        return json.load(reply)


build = read("/__p07_build")
expected = {
    5193: "cfffa4ce7a0a1e76d666ffaadc4290c829040ace",
    5198: "cca3945a33118b62e3af71c7802b64f2497463b0",
}
assert build["source_commit"] == expected[args.port]
assert build["database"] == "isolated disposable SQLite fixture"
workspaces = read("/api/workspaces")
ws = next(x["id"] for x in workspaces if x["name"] == "P07 Preview Workshop")
threads = read(f"/api/workspaces/{ws}/conversations?assistant=true")
assert len(threads["items"]) == 1
assistant = f"{base}/workspaces/{ws}/assistant/{threads['items'][0]['id']}"
results = []
with sync_playwright() as playwright:
    for theme in ("light","dark"):
        with playwright.chromium.launch(executable_path="/usr/bin/google-chrome",chromium_sandbox=True) as account:
            page = account.new_page(viewport={"width":390,"height":440},color_scheme=theme,service_workers="block")
            rejected = []

            def read_only(route):
                request = route.request
                if request.url.startswith(base+"/") and request.method in ("GET","HEAD"):
                    route.continue_()
                else:
                    rejected.append(request.method)
                    route.abort()

            page.route("**/*",read_only)
            page.goto(assistant)
            editor = page.get_by_role("textbox",name="Message the Assistant")
            expect(editor).to_be_editable()
            page.evaluate("window.__p07SameDocument = true")
            draft = "Keep this unsent draft\nSYNTHETIC-ORDER"
            editor.fill(draft)
            page.get_by_role("button",name="Open workspace navigation").click()
            page.get_by_role("link",name="Home",exact=True).filter(visible=True).last.click()
            expect(page).to_have_url(f"{base}/workspaces/{ws}/overview")
            assert page.evaluate("window.__p07SameDocument === true")
            page.go_back()
            expect(page).to_have_url(assistant)
            expect(editor).to_be_editable()
            assert page.evaluate("window.__p07SameDocument === true")
            back_preserved = editor.input_value() == draft
            editor.fill(draft)
            expect(editor).to_have_value(draft)
            old = editor.element_handle()
            with page.expect_response(f"**/workspaces/{ws}/capabilities") as pending:
                page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
            assert pending.value.ok and pending.value.json()["edit"] is True
            page.wait_for_function("(node) => !node.isConnected",arg=old)
            expect(editor).to_be_editable()
            preserved = editor.input_value() == draft
            assert not rejected
            results.append({"theme":theme,"back_forward_preserved":back_preserved,
                            "refresh_preserved":preserved,"restored_role":pending.value.json()["role"],
                            "editor_remounted":True,"mutating_requests":len(rejected)})
args.output.write_text(json.dumps({"build":build,"results":results},indent=2)+"\n")
print(json.dumps(results))
sys.exit(int(any(not row["refresh_preserved"] for row in results)))
