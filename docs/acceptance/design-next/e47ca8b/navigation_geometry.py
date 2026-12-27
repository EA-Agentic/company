"""Measure visible keyboard focus in the production mobile navigation drawer."""
import argparse
from collections import Counter
import json
from pathlib import Path
import tempfile
import re

from playwright.sync_api import expect, sync_playwright

from smoke_navigation_contrast import opaque
from smoke_ux1_accessibility_browser import contrast
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import install

GEOMETRY = """el => {
  const panel = el.closest('dialog'), rect = el.getBoundingClientRect();
  const box = panel.getBoundingClientRect(), style = getComputedStyle(el);
  const thickness = parseFloat(style.outlineWidth), offset = parseFloat(style.outlineOffset);
  const gap = Math.max(0, thickness + offset);
  const left = Math.max(0, box.left + panel.clientLeft), top = Math.max(0, box.top + panel.clientTop);
  const right = Math.min(innerWidth, left + panel.clientWidth);
  const bottom = Math.min(innerHeight, top + panel.clientHeight);
  const points = [0.1, 0.5, 0.9].flatMap(x => [0.1, 0.5, 0.9].map(y =>
      el.contains(document.elementFromPoint(rect.left + rect.width*x, rect.top + rect.height*y))));
  const textRects = [];
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!node.textContent.trim()) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    textRects.push(...range.getClientRects());
  }
  return {
    textClipped: textRects.some(r => r.left < rect.left-1 || r.right > rect.right+1 ||
                                    r.top < rect.top-1 || r.bottom > rect.bottom+1),
    active: el === document.activeElement, focusVisible: el.matches(':focus-visible'),
    label: el.getAttribute('aria-label') || el.innerText,
    thickness, offset, style: style.outlineStyle, foreground: style.outlineColor,
    background: getComputedStyle(panel).backgroundColor,
    outlineFullyVisible: rect.left-gap >= left-1 && rect.top-gap >= top-1 &&
                         rect.right+gap <= right+1 && rect.bottom+gap <= bottom+1,
    visiblePoints: points.filter(Boolean).length,
    topOutlineClearance: Math.round((rect.top-gap-top)*100)/100,
    bottomOutlineClearance: Math.round((bottom-rect.bottom-gap)*100)/100,
    scrollTop: panel.scrollTop, scrollRange: panel.scrollHeight-panel.clientHeight,
    drawerOverflow: panel.scrollWidth-panel.clientWidth,
    forcedColors: matchMedia('(forced-colors: active)').matches,
    cssWidth: innerWidth, cssHeight: innerHeight, dpr: devicePixelRatio,
    lineHeight: style.lineHeight, letterSpacing: style.letterSpacing, wordSpacing: style.wordSpacing,
  };
}"""

SPACING = """
* {line-height:1.5 !important;letter-spacing:.12em !important;word-spacing:.16em !important}
p {margin-block-end:2em !important}
"""

def effective_ink(value, backdrop):
    """Composite Chromium's translucent forced-color outline over its solid surface."""
    match = re.fullmatch(r"rgba\((\d+), (\d+), (\d+), ([0-9.]+)\)", value)
    if not match:
        return opaque(value)
    *foreground, alpha = match.groups()
    opacity = float(alpha)
    background = [int(backdrop[i:i+2],16) for i in (1,3,5)]
    return "#" + "".join(f"{round(int(fg)*opacity + bg*(1-opacity)):02x}"
                         for fg,bg in zip(foreground,background,strict=True))

def read_only_fixture(page, origin):
    def boundary(route):
        req = route.request
        if not req.url.startswith(origin + "/") or req.method not in ("GET", "HEAD"):
            return route.abort()
        return route.continue_()
    page.route("**/*", boundary)
    return install(page, WORKSPACE, records=recovery_records(), workspace_name="Keyboard rehearsal")

def capture(page, path, physical):
    if physical:
        session = page.context.new_cdp_session(page)
        try:
            import base64
            result = session.send("Page.captureScreenshot", {"format":"png","fromSurface":True,
                                                            "captureBeyondViewport":False})
            path.write_bytes(base64.b64decode(result["data"]))
        finally:
            session.detach()
    else:
        page.screenshot(path=str(path), animations="disabled")

def check(page, args, theme, profile, zoom_worker=None, factor=1):
    case = {"profile":profile, "theme":theme, "actual_zoom_factor":1, "targets":[]}
    root = f"{args.base_url}/workspaces/{WORKSPACE}"
    page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
    unexpected = read_only_fixture(page, args.base_url)
    try:
        page.goto(root+"/overview", wait_until="networkidle")
        if zoom_worker:
            measured = zoom_worker.evaluate("""async ({origin,factor}) => {
                const tab = (await chrome.tabs.query({})).find(t => t.url?.startsWith(origin + '/'));
                await chrome.tabs.setZoomSettings(tab.id,{mode:'automatic',scope:'per-tab'});
                await chrome.tabs.setZoom(tab.id,factor);
                return chrome.tabs.getZoom(tab.id);
            }""", {"origin":args.base_url,"factor":factor})
            assert abs(measured-factor) < 1e-6
            page.wait_for_function("f=>Math.abs(devicePixelRatio-f)<1e-6 && visualViewport.scale===1", arg=factor)
            case["actual_zoom_factor"] = measured
        if profile == "text-spacing":
            page.add_style_tag(content=SPACING)
        page.evaluate("document.fonts.ready")
        trigger = page.get_by_role("button", name="Open workspace navigation")
        trigger.press("Enter")
        nav = page.get_by_role("dialog", name="Workspace sections")
        expect(nav).to_be_visible()
        targets = nav.locator("button:visible:enabled, a[href]:visible")
        assert targets.count() == 14
        for index in range(targets.count()):
            target = targets.nth(index)
            for _ in range(20):
                if target.evaluate("el => el === document.activeElement && el.matches(':focus-visible')"):
                    break
                page.keyboard.press("Tab")
            page.evaluate("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
            row = target.evaluate(GEOMETRY)
            backdrop = opaque(row["background"])
            row["contrast"] = round(contrast(effective_ink(row["foreground"],backdrop),backdrop),4)
            assert row["active"] and row["focusVisible"], row["label"]
            case["targets"].append(row)
            if not row["outlineFullyVisible"] and "first_clipping_capture" not in case:
                first = f"clipped-{profile}-{theme}-{row['cssWidth']}.png"
                capture(page,args.output/first,bool(zoom_worker))
                case["first_clipping_capture"] = first
        name = f"drawer-{profile}-{theme}-{case['targets'][0]['cssWidth']}.png"
        capture(page, args.output/name, bool(zoom_worker))
        case["screenshot"] = name
        page.keyboard.press("Escape")
        expect(nav).to_be_hidden()
        expect(trigger).to_be_focused()
        expect(trigger).to_have_attribute("aria-expanded","false")
        case["escape_and_return"] = "PASS"
        case["horizontal_overflow"] = page.evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth")
        assert not unexpected, unexpected
        assert all(row["style"]=="solid" and row["thickness"]>=2 and row["offset"]>0 for row in case["targets"])
        case["clipped_labels"] = sum(row["textClipped"] for row in case["targets"])
        case["clipped_outlines"] = sum(not row["outlineFullyVisible"] for row in case["targets"])
        case["occluded_controls"] = sum(row["visiblePoints"]==0 for row in case["targets"])
        case["below_threshold"] = sum(row["contrast"]<3 for row in case["targets"])
        case["status"] = "FAIL" if any((
            case["clipped_outlines"], case["occluded_controls"], case["below_threshold"],
            case["horizontal_overflow"]>1, any(row["drawerOverflow"]>1 for row in case["targets"]),
            profile=="text-spacing" and case["clipped_labels"]
        )) else "PASS"
    except Exception as error:
        case.update(status="FAIL",error_class=type(error).__name__,observation=str(error)[:450])
    finally:
        page.close()
    return case

def run(args):
    rows = []
    with sync_playwright() as pw:
        with pw.chromium.launch(executable_path=args.chrome) as browser:
            version = browser.version
            for profile, width, height in (("normal",320,740),("normal",390,844),("scroll",390,440),
                                           ("forced-colors",320,740),("text-spacing",320,740),
                                           ("text-spacing",390,844)):
                for theme in ("light","dark"):
                    page = browser.new_page(viewport={"width":width,"height":height},color_scheme=theme,
                                            forced_colors="active" if profile=="forced-colors" else "none",
                                            reduced_motion="reduce",service_workers="block")
                    rows.append(check(page,args,theme,profile))
        with tempfile.TemporaryDirectory(prefix="navigation-zoom-") as work:
            folder = Path(work)
            ext = folder/"extension"
            ext.mkdir()
            (ext/"manifest.json").write_text(json.dumps({"manifest_version":3,"name":"Loopback zoom fixture",
                "version":"1.0","permissions":["tabs"],"background":{"service_worker":"worker.js"}}))
            (ext/"worker.js").write_text("chrome.runtime.onInstalled.addListener(() => {});")
            for factor,width,height in ((2,1366,768),(4,1280,900)):
                for theme in ("light","dark"):
                    context = pw.chromium.launch_persistent_context(str(folder/f"profile-{factor}-{theme}"),
                        headless=True,executable_path=pw.chromium.executable_path,no_viewport=True,
                        color_scheme=theme,reduced_motion="reduce",
                        args=[f"--window-size={width},{height}",f"--disable-extensions-except={ext}",f"--load-extension={ext}"])
                    try:
                        worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
                        rows.append(check(context.pages[0],args,theme,f"zoom-{factor*100}",worker,factor))
                    finally:
                        context.close()
    results = dict(Counter(case["status"] for case in rows))
    (args.output/"geometry.json").write_text(json.dumps({"browser":version,"counts":results,"cases":rows},indent=2)+"\n")
    print(json.dumps(results))
    return int(any(row["status"]=="FAIL" for row in rows))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url",default="http://127.0.0.1:5173")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--chrome",default="/usr/bin/google-chrome")
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    raise SystemExit(run(args))
