"""Reproduce the permission-refresh draft loss without a browser observer wrapper."""
import argparse
import json
from pathlib import Path
import sys

from playwright.sync_api import expect

source = Path("scripts/smoke_workspace_assistant_browser.py")
draft = "Keep this unsent draft\nSYNTHETIC-ORDER"
cases = []


def probe(page, theme, writes):
    editor = page.get_by_role("textbox", name="Message the Assistant")
    editor.fill(draft)
    expect(editor).to_have_value(draft)
    old = editor.element_handle()
    url = page.url
    calls = len(writes)
    scope = page.url.split("/assistant")[0].split("/workspaces/")[1]
    permissions = "**/workspaces/" + scope + "/capabilities"
    with page.expect_response(permissions) as current:
        page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
    assert current.value.ok
    response = current.value.json()
    assert response["edit"] is True and response["role"] == "operator"
    page.wait_for_function("(element) => !element.isConnected", arg=old)
    expect(editor).to_be_editable()
    assert page.url == url and len(writes) == calls
    value = editor.input_value()
    cases.append({"theme":theme,"same_url":True,"editor_restored":True,"remounted":True,
                  "granted_role":response["role"],"writes":0,"preserved":value==draft,
                  "draft_after_refresh":"preserved" if value==draft else "empty" if not value else "different"})
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/"draft-refresh.json").write_text(json.dumps(cases,indent=2)+"\n")
    editor.fill("Follow up on the work")


parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--base-url",required=True)
parser.add_argument("--output",type=Path,required=True)
args=parser.parse_args()
text=source.read_text()
text=text.replace('for width, theme in ((1360, "light"), (390, "light"), (390, "dark")):',
                  'for width, theme in ((390, "light"), (390, "dark")):')
begin=text.index("            if width == 390:\n                page.set_viewport_size")
end=text.index('            page.locator(\'.assistant-composer input[type=file]\').set_input_files({\n                "name":"evidence.txt"',begin)
text=text[:begin]+"            probe(page, theme, writes)\n"+text[end:]
scope={"__name__":"retained_assistant_fixture","__file__":str(source),"probe":probe}
exec(compile(text,str(source),"exec"),scope)
scope["run"](args.base_url, "/usr/bin/google-chrome", args.output)
print(json.dumps(cases))
sys.exit(int(len(cases)!=2 or any(not row["preserved"] for row in cases)))
