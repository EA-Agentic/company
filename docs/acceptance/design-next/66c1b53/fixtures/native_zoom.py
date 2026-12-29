"""Re-run the retained geometry probe with real Chrome zoom on an isolated X display."""
import argparse
from collections import Counter
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
import time

from playwright.sync_api import expect, sync_playwright

retained=runpy.run_path("docs/acceptance/design-next/e47ca8b/navigation_geometry.py")
measure=retained["check"]

class ChromeZoom:
    """Issue real browser shortcuts and read the measured browser zoom ratio."""
    def __init__(self,page,pid):
        self.page=page
        self.pid=pid

    def evaluate(self,_script,parameters):
        factor=parameters["factor"]
        ids=subprocess.check_output(["xdotool","search","--onlyvisible","--pid",str(self.pid)],text=True).split()
        assert ids
        subprocess.run(["xdotool","windowfocus","--sync",ids[0]],check=True,timeout=8)
        subprocess.run(["xdotool","key","--clearmodifiers","ctrl+0"],check=True,timeout=8)
        self.page.wait_for_function("()=> Math.abs(devicePixelRatio-1)<1e-6")
        for _ in range({2:5,4:8}[factor]):
            subprocess.run(["xdotool","key","--clearmodifiers","ctrl+plus"],check=True,timeout=8)
            time.sleep(.14)
        self.page.wait_for_function("f=>Math.abs(devicePixelRatio-f)<1e-6 && visualViewport.scale===1",arg=factor)
        return self.page.evaluate("devicePixelRatio")

def save(path,data):
    path.write_text(json.dumps(data,indent=2)+"\n")

def start(profile,chrome,width,height,base):
    process=subprocess.Popen([chrome,"--remote-debugging-port=0",f"--user-data-dir={profile}",
        "--no-first-run","--no-default-browser-check","--disable-background-networking","--disable-component-update",
        "--disable-sync","--no-proxy-server","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
        f"--window-size={width},{height}","--window-position=0,0",base+"/__p07_build"],
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(125):
            port=Path(profile)/"DevToolsActivePort"
            if port.exists():
                return process,port.read_text().splitlines()[0]
            if process.poll() is not None:
                break
            time.sleep(.12)
        raise RuntimeError("The isolated headed Chrome did not expose a CDP port.")
    except Exception:
        if process.poll() is None: process.terminate()
        raise

def main(args):
    args.output.mkdir(parents=True,exist_ok=True)
    records,primary=[],[]
    fixtures=json.loads((args.output.parent/"preview-workspaces.json").read_text())
    with sync_playwright() as pw:
        if not args.zoom_only and not args.app:
            with pw.chromium.launch(executable_path=args.chrome) as browser:
                for profile,width,height in (("normal",320,740),("normal",390,844),("scroll",390,440),
                                              ("forced-colors",320,740),("text-spacing",320,740),("text-spacing",390,844)):
                    for theme in ("light","dark"):
                        page=browser.new_page(viewport={"width":width,"height":height},color_scheme=theme,
                                             forced_colors="active" if profile=="forced-colors" else "none",
                                             reduced_motion="reduce",service_workers="block")
                        records.append(measure(page,args,theme,profile))
        sizes=() if args.normal_only else ((2,1366,768),(4,1280,900))
        for factor,width,height in sizes:
            for theme in ("light","dark"):
                with TemporaryDirectory(prefix="native-zoom-profile-") as directory:
                    process,port=start(directory,args.chrome,width,height,args.base_url)
                    try:
                        browser=pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                        page=browser.contexts[0].pages[0]
                        page.emulate_media(color_scheme=theme,reduced_motion="reduce")
                        control=ChromeZoom(page,process.pid)
                        if args.app:
                            page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
                            page.route("**/*",lambda r:r.continue_() if r.request.method=="GET" and r.request.url.startswith(args.base_url+"/") else r.abort())
                            for slug,title in (("overview","Work in focus"),("tasks","Work queue"),("assistant","What would you like to get done?")):
                                row={"route":slug,"theme":theme,"zoom_percent":factor*100}
                                try:
                                    page.goto(f"{args.base_url}/workspaces/{fixtures['populated']}/{slug}",wait_until="networkidle")
                                    if slug=="overview":
                                        row["measured_zoom_factor"]=control.evaluate("",{"factor":factor})
                                    else:
                                        row["measured_zoom_factor"]=page.evaluate("devicePixelRatio")
                                    assert abs(row["measured_zoom_factor"]-factor)<1e-6
                                    expect(page.get_by_role("heading",name=title,exact=True)).to_be_visible(timeout=12000)
                                    row.update(page.evaluate("""()=>({css_width:innerWidth,outer_width:outerWidth,
                                        css_height:innerHeight,dpr:devicePixelRatio,visual_scale:visualViewport.scale,
                                        overflow:document.documentElement.scrollWidth-document.documentElement.clientWidth})"""))
                                    assert row["visual_scale"]==1 and row["overflow"]==0
                                    shot=f"zoom-{slug}-{theme}-{factor*100}.png"
                                    retained["capture"](page,args.output.parent/"screenshots"/shot,True)
                                    row.update(status="PASS",artifact=shot)
                                except Exception as error:
                                    row.update(status="FAIL",error_class=type(error).__name__,observation=str(error)[:450])
                                primary.append(row)
                                save(args.output.parent/"actual-zoom.json",primary)
                        else:
                            records.append(measure(page,args,theme,f"zoom-{factor*100}",control,factor))
                    finally:
                        if process.poll() is None:process.terminate()
                        process.wait(timeout=12)
        if args.app:
            print(dict(Counter(row["status"] for row in primary)))
            return int(any(row["status"]!="PASS" for row in primary))
        if args.zoom_only:
            save(args.output/"zoom-profiles.json",records)
        else:
            counts=dict(Counter(row["status"] for row in records))
            save(args.output/"geometry.json",{"browser":subprocess.check_output([args.chrome,"--version"],text=True).strip(),
                     "zoom_method":"Real browser keyboard shortcuts on a new Xvfb display with measured DPR at visual scale 1",
                     "counts":counts,"cases":records})
            print(counts)
    return int(any(row["status"]!="PASS" for row in records))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--chrome",default="/usr/bin/google-chrome")
    parser.add_argument("--base-url",default="http://127.0.0.1:5173")
    parser.add_argument("--zoom-only",action="store_true")
    parser.add_argument("--normal-only",action="store_true")
    parser.add_argument("--app",action="store_true")
    raise SystemExit(main(parser.parse_args()))
