"""Capture reachable advanced read-only states from the disposable service."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

out=Path(sys.argv[1])
origin="http://127.0.0.1:5173"
wid=json.loads((out/"preview-workspaces.json").read_text())["populated"]
cases=[]
with sync_playwright() as pw,pw.chromium.launch(executable_path="/usr/bin/google-chrome") as browser:
    for color in ("light","dark"):
        page=browser.new_page(viewport={"width":1366,"height":768},color_scheme=color,service_workers="block")
        page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{color}')")
        page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(origin+"/")
                   and route.request.method in ("GET","HEAD") else route.abort())
        for screen, route, kind, name in (
            ("S16","knowledge","button","Memory"),("S17","team","button","Skills"),
            ("S19","settings","link","Models and spending"),("S20","settings","link","Members and access"),
            ("S21","settings","link","Tools and connections"),("S22","settings","link","Configuration versions"),
            ("S24","settings","link","Operations and recovery"),("S25","settings","link","Workspace"),
        ):
            row={"screen":screen,"route":route,"state":"read-only entry","theme":color,"viewport":[1366,768],
                "evidence_class":"real_disposable_restricted_api"}
            try:
                errors=[]
                def check(res):
                    if res.url.startswith(origin+"/api/") and res.status>=500:
                        errors.append(res.status)
                page.on("response",check)
                page.goto(f"{origin}/workspaces/{wid}/{route}",wait_until="networkidle",timeout=12000)
                button=page.get_by_role(kind,name=name,exact=True).first
                expect(button).to_be_visible(timeout=5000)
                button.press("Enter")
                page.wait_for_timeout(350)
                row["http_5xx"]=len(errors)
                row["overflow_css_px"]=page.evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth")
                file=out/"screenshots"/f"advanced-{screen.lower()}-{color}.png"
                page.screenshot(path=str(file))
                row.update(artifact=file.name,sha256=sha256(file.read_bytes()).hexdigest(),
                           status="PASS" if row["http_5xx"]==row["overflow_css_px"]==0 else "FAIL")
            except Exception as error:
                row.update(status="FAIL",error_class=type(error).__name__)
            finally:
                page.remove_listener("response",check)
            cases.append(row)
            (out/"advanced-screens.json").write_text(json.dumps(cases,indent=2)+"\n")
        page.close()
print({status:sum(r["status"]==status for r in cases) for status in {"PASS","FAIL"}})
