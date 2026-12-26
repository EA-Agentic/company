"""Measure true Chromium tab zoom using a local non-networked test extension."""
from collections import Counter
import base64
import struct
import json
from pathlib import Path
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

out=Path(sys.argv[1])
origin="http://127.0.0.1:5173"
wid=json.loads((out/"preview-workspaces.json").read_text())["populated"]
cases=[]
with tempfile.TemporaryDirectory(prefix="p07-real-zoom-") as work,sync_playwright() as pw:
    path=Path(work)
    extension=path/"zoom"
    extension.mkdir()
    (extension/"manifest.json").write_text(json.dumps({"manifest_version":3,"name":"Fixture tab zoom","version":"1.0",
      "permissions":["tabs"],"background":{"service_worker":"worker.js"}}))
    (extension/"worker.js").write_text("chrome.runtime.onInstalled.addListener(() => {});")
    for factor, width, height in ((2,1366,768),(4,1280,900)):
        ctx=pw.chromium.launch_persistent_context(str(path/f"profile-{factor}"),headless=True,executable_path=pw.chromium.executable_path,
          no_viewport=True,args=[f"--window-size={width},{height}",f"--disable-extensions-except={extension}",
                                f"--load-extension={extension}"])
        try:
            worker=ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker",timeout=10000)
            page=ctx.pages[0]
            page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(origin+"/")
                       and route.request.method in ("GET","HEAD") else route.abort())
            for theme in ("light","dark"):
                page.goto(f"{origin}/__p07_build")
                page.evaluate("theme=>localStorage.setItem('agentic-company:appearance',theme)",theme)
                for slug,title in (("overview","Work in focus"),("tasks","Work queue"),("assistant","What would you like to get done?")):
                    row={"viewport_requested":[width,height],"theme":theme,"route":slug,"zoom_percent":factor*100}
                    try:
                        page.goto(f"{origin}/workspaces/{wid}/{slug}",wait_until="networkidle",timeout=12000)
                        expect(page.locator("html")).to_have_attribute("data-appearance",theme,timeout=5000)
                        row["actual_theme"]=page.locator("html").get_attribute("data-appearance")
                        actual=worker.evaluate('''async ({origin,factor})=>{const tabs=await chrome.tabs.query({});
                          const tab=tabs.find(x=>x.url?.startsWith(origin+"/"));
                          await chrome.tabs.setZoomSettings(tab.id,{mode:"automatic",scope:"per-tab"});
                          await chrome.tabs.setZoom(tab.id,factor);return chrome.tabs.getZoom(tab.id);}''',
                          {"origin":origin,"factor":factor})
                        row["measured_zoom_factor"] = actual
                        assert abs(actual-factor)<1e-6
                        page.wait_for_function("factor => Math.abs(devicePixelRatio - factor) < 1e-6 && visualViewport.scale === 1",arg=factor)
                        expect(page.get_by_role("heading",name=title,exact=True)).to_be_visible(timeout=5000)
                        row.update(page.evaluate("""()=>({css_width:innerWidth,outer_width:outerWidth,
                          dpr:devicePixelRatio,visual_scale:visualViewport.scale,
                          overflow:document.documentElement.scrollWidth-document.documentElement.clientWidth})"""))
                        shot=f"zoom-{slug}-{theme}-{factor*100}.png"
                        session=ctx.new_cdp_session(page)
                        try:
                            captured=session.send("Page.captureScreenshot",{"format":"png",
                                "fromSurface":True,"captureBeyondViewport":False})
                        finally:
                            session.detach()
                        pixels=base64.b64decode(captured["data"])
                        pixel_width,pixel_height=struct.unpack(">II",pixels[16:24])
                        row["capture_physical_pixels"]=[pixel_width,pixel_height]
                        assert pixel_width >= row["css_width"]*factor-4
                        (out/"screenshots"/shot).write_bytes(pixels)
                        row.update(artifact=shot,status="PASS" if row["overflow"]==0 else "FAIL")
                    except Exception as error:
                        row.update(status="FAIL",error_class=type(error).__name__)
                    cases.append(row)
                    (out/"actual-zoom.json").write_text(json.dumps(cases,indent=2)+"\n")
        finally:
            ctx.close()
print(dict(Counter(row["status"] for row in cases)))
