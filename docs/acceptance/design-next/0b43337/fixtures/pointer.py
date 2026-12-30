"""Prove a physical click is delivered to Save after a remount without sending a request."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys
from playwright.sync_api import expect, sync_playwright

out = Path(sys.argv[1])
fixture = json.loads((out / "local/fixture-private.json").read_text())
m = runpy.run_path(str(Path(__file__).with_name("real_matrix.py")))
base = m["BASE"]
path = f'{base}/workspaces/{fixture["workspaces"]["primary"]}/assistant/{fixture["threads"]["local"]["primary"][0]}'
results = []
with sync_playwright() as pw, pw.chromium.launch(
    executable_path="/usr/bin/google-chrome", chromium_sandbox=True, args=["--no-proxy-server"]
) as browser:
    for theme in ("light","dark"):
        for height in (440,225):
            page = browser.new_page(viewport={"width":390,"height":height},color_scheme=theme,service_workers="block")
            page.add_init_script(m["observer"])
            blocked = []

            def guard(resource):
                request = resource.request
                if request.url.startswith(base+"/") and request.method in {"GET","HEAD"}:
                    resource.continue_()
                else:
                    blocked.append(request.method)
                    resource.abort()

            page.route("**/*",guard)
            row={"theme":theme,"width":390,"height":height}
            try:
                page.goto(path,wait_until="domcontentloaded")
                field=page.get_by_role("textbox",name="Message the Assistant")
                form=page.locator(".assistant-composer")
                old=m["active_form"](page,form)
                field.fill(m["DRAFT"])
                m["attachment"](page)
                field.evaluate("(node, selection) => node.setSelectionRange(...selection)", m["SELECTION"])
                page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
                page.wait_for_function("(node) => !node.isConnected",arg=old)
                m["active_form"](page,form)
                assert m["attachment_bytes"](page)==sha256(m["PNG"]).hexdigest()
                send=page.get_by_role("button",name="Save request",exact=True)
                expect(send).to_be_enabled()
                coords = send.evaluate("""button => {
                  const {x,y,width,height} = button.getBoundingClientRect();
                  const center = [x+width/2,y+height/2];
                  const target = document.elementFromPoint(...center);
                  window.__p07Click = 0;
                  window.addEventListener('click', event => {
                    if (button.contains(event.target) && event.isTrusted) {
                      window.__p07Click++;
                      event.preventDefault();
                      event.stopImmediatePropagation();
                    }
                  }, { capture: true, once: true });
                  return { center, hit: button.contains(target) };
                }""")
                assert coords["hit"], "Center missed the enabled Save from the first decoded layout"
                page.mouse.click(*coords["center"])
                assert page.evaluate("window.__p07Click") == 1
                assert not blocked
                row.update(status="PASS", physical_click_delivered=True, writes=0, center=coords["center"])
            except Exception as error:
                row.update(status="FAIL",error=f"{type(error).__name__}: {str(error).splitlines()[0] or 'Assertion failed'}")
                page.screenshot(path=out/f"pointer-{theme}-{height}-failure.png",animations="disabled",timeout=3000)
            finally:
                results.append(row)
                (out/"pointer.json").write_text(json.dumps(results,indent=2)+"\n")
                page.close()
sys.exit(any(row["status"]!="PASS" for row in results))
