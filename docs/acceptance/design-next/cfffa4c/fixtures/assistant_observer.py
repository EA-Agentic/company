"""Measure the shipped Assistant after the repository's isolated thread journey."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from playwright.sync_api import expect

source = Path("scripts/smoke_workspace_assistant_browser.py")
geometry_js = """() => {
    const rect = el => {
      if (!el) return null;
      const r = el.getBoundingClientRect();
      return {x:r.x,y:r.y,width:r.width,height:r.height,bottom:r.bottom,right:r.right};
    };
    const field = document.querySelector('.assistant-composer textarea');
    const send = document.querySelector('.assistant-send');
    const panel = document.querySelector('.conversation-content');
    const transcript = document.querySelector('.conversation-transcript');
    const t = send?.getBoundingClientRect();
    const p = t ? document.elementFromPoint(t.x+t.width/2,t.y+t.height/2) : null;
    const viewport = visualViewport;
    return {width:innerWidth,height:innerHeight,dpr:devicePixelRatio,
        visual:{width:viewport.width,height:viewport.height,left:viewport.offsetLeft,
            top:viewport.offsetTop,scale:viewport.scale}, documentScrollY:scrollY,
        observedComposer:window.__p07Observation(field.closest('.assistant-composer')),
        observedPanel:window.__p07Observation(panel),
        attachmentFitsPanel:(t.bottom-field.getBoundingClientRect().top)<=panel.clientHeight-10,
        scrollClientHeight:panel.clientHeight,
        scrollCapacity:panel.scrollHeight-panel.clientHeight,
        room:panel.style.getPropertyValue('--assistant-thread-room'),
        textarea:rect(field),save:rect(send),panel:rect(panel),transcript:rect(transcript),
        attachments:rect(document.querySelector('.conversation-attachments ul')),
        attachmentRemove:rect(document.querySelector('.conversation-attachments li button')),
        textareaFocused:document.activeElement===field,saveFocused:document.activeElement===send,
        pointerHitsSave:!!send?.contains(p),panelScroll:panel.scrollTop,
        transcriptScroll:transcript.scrollTop,transcriptScrollHeight:transcript.scrollHeight};
}"""
draft = "Follow up on the work\nORDER-SAMPLE-SKU-1"
rows = []
profile_args = None


def visible(bounds, visual):
    return bool(bounds and bounds["height"] > 0 and bounds["width"] > 0
                and bounds["x"] >= visual["left"] - 1
                and bounds["right"] <= visual["left"] + visual["width"] + 1
                and bounds["y"] >= visual["top"] - 1
                and bounds["bottom"] <= visual["top"] + visual["height"] + 1)


def snapshot(page):
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    page.wait_for_timeout(450)
    result = page.evaluate(geometry_js)
    result["textareaVisible"] = visible(result["textarea"], result["visual"])
    result["saveVisible"] = visible(result["save"], result["visual"])
    result["transcriptPresent"] = bool(result["transcript"] and result["transcript"]["height"] > 0)
    return result


def click_native_zoom(page, factor):
    def shortcut(key):
        subprocess.run(["xdotool", "key", "--clearmodifiers", key], check=True, timeout=6)

    wins = subprocess.check_output(["xdotool", "search", "--onlyvisible", "--class", "chrome"], text=True).split()
    subprocess.run(["xdotool", "windowfocus", "--sync", wins[-1]], check=True, timeout=6)
    shortcut("ctrl+0")
    page.wait_for_function("() => devicePixelRatio===1")
    for _ in range({1:0,2:5,4:8}[factor]):
        shortcut("ctrl+plus")
        time.sleep(0.13)
    page.wait_for_function("f=>Math.abs(devicePixelRatio-f)<1e-6 && visualViewport.scale===1", arg=factor)


def assistant_probe(page, theme, png):
    composer = page.get_by_role("textbox", name="Message the Assistant")
    send = page.get_by_role("button", name="Save request", exact=True)
    targets = [("390x440",390,440,1), ("320x440",320,440,1), ("390x360",390,360,1),
               ("landscape-844x390",844,390,1), ("desktop-1366x768",1366,768,1),
               ("short-390x225",390,225,1)] if not profile_args.native_zoom else [
                   ("browser-zoom-200",0,0,2),("browser-zoom-400",0,0,4)]
    for name,w,h,zoom in targets:
        row = {"case": name, "theme": theme, "zoom_requested":zoom,
               "environment":"actual Chrome page zoom" if profile_args.native_zoom else "CSS viewport resize"}
        if profile_args.only and name != profile_args.only:
            continue
        local_errors = []
        try:
            if not profile_args.native_zoom:
                page.set_viewport_size({"width":390,"height":900})
            else:
                click_native_zoom(page, 1)
            composer.fill(draft)
            expect(composer).to_be_focused()
            if profile_args.native_zoom:
                click_native_zoom(page, zoom)
            else:
                page.set_viewport_size({"width":w,"height":h})
            row["before_attachment"] = snapshot(page)
            if profile_args.only:
                page.screenshot(path=profile_args.output/f"{name}-{theme}-before-attachment.png",
                                animations="disabled")
            page.locator('.assistant-composer input[type=file]').set_input_files(
                {"name":"synthetic-order.png","mimeType":"image/png","buffer":png})
            remove = page.get_by_role("button",name="Remove synthetic-order.png")
            expect(remove).to_be_visible(timeout=5000)
            row["after_attachment"] = snapshot(page)
            if profile_args.only:
                row["transcript_scroll"] = page.locator(".conversation-transcript").evaluate("""element => {
                  const before = element.scrollTop;
                  element.scrollTop = before ? 0 : element.scrollHeight;
                  const after = element.scrollTop;
                  element.scrollTop = before;
                  return {before,after,clientHeight:element.clientHeight,height:element.scrollHeight};
                }""")
            expect(composer).to_have_value(draft)
            screenshot = profile_args.output/f"{name}-{theme}.png"
            page.screenshot(path=screenshot, animations="disabled")
            row["capture"] = screenshot.name
            row["sha256"] = hashlib.sha256(screenshot.read_bytes()).hexdigest()
            for phase in ("before_attachment","after_attachment"):
                item = row[phase]
                if not item["textareaFocused"] or not item["textareaVisible"]:
                    local_errors.append(f"{phase}: focused textarea not fully visible")
                if not item["transcriptPresent"]:
                    local_errors.append(f"{phase}: transcript has no height")
                if (item["height"] > 360 and item["width"] <= 850) and (
                        not item["saveVisible"] or not item["pointerHitsSave"]):
                    local_errors.append(f"{phase}: save control is clipped or its center is obscured")
            for _ in range(25):
                if send.evaluate("e=>document.activeElement===e"):
                    break
                page.keyboard.press("Tab")
            row["keyboard_save"] = snapshot(page)
            if not (row["keyboard_save"]["saveFocused"] and row["keyboard_save"]["saveVisible"]
                    and row["keyboard_save"]["pointerHitsSave"]):
                local_errors.append("keyboard: Save request did not receive fully visible focus")
            remove.click()
            expect(remove).to_have_count(0)
            if profile_args.native_zoom:
                click_native_zoom(page, 1)
            else:
                page.set_viewport_size({"width":390,"height":900})
            composer.focus()
            row["restored"] = snapshot(page)
            expect(composer).to_have_value(draft)
            row["attachment_and_draft_roundtrip"] = True
        except Exception as error:
            local_errors.append(type(error).__name__ + ": " + str(error).splitlines()[0][:230])
        row["errors"] = local_errors
        row["status"] = "FAIL" if local_errors else "PASS"
        rows.append(row)
        (profile_args.output/"matrix.json").write_text(json.dumps(rows,indent=2)+"\n")
    composer.fill("Follow up on the work")


def main():
    global profile_args
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url",required=True)
    parser.add_argument("--chrome", default="/usr/bin/google-chrome")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--native-zoom",action="store_true")
    parser.add_argument("--only")
    profile_args=parser.parse_args()
    args=profile_args
    args.output.mkdir(parents=True,exist_ok=True)
    text=source.read_text()
    assert text.count('for width, theme in ((1360, "light"), (390, "light"), (390, "dark")):')==1
    text=text.replace('for width, theme in ((1360, "light"), (390, "light"), (390, "dark")):',
                      'for width, theme in ((390, "light"), (390, "dark")):')
    a=text.index("            if width == 390:\n                page.set_viewport_size")
    b=text.index("            page.locator('.assistant-composer input[type=file]').set_input_files({\n                \"name\":\"evidence.txt\"", a)
    text=text[:a]+"            assistant_probe(page, theme, PNG)\n"+text[b:]
    if args.native_zoom:
        text=text.replace("playwright.chromium.launch(headless=True, executable_path=chrome)",
             """playwright.chromium.launch(executable_path=chrome,headless=False,chromium_sandbox=True,
                  args=['--window-size=1366,900','--window-position=0,0',
                  '--disable-background-networking','--no-proxy-server','--password-store=basic',
                  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])""")
        text=text.replace('viewport={"width": width, "height": 900}, color_scheme=theme',
                          'no_viewport=True, color_scheme=theme')
    else:
        text=text.replace("playwright.chromium.launch(headless=True, executable_path=chrome)",
                          "playwright.chromium.launch(headless=True, executable_path=chrome, chromium_sandbox=True)")
    observe = """(() => {
        const observed = new WeakSet();
        const calls = new WeakMap();
        const Base = window.ResizeObserver;
        window.ResizeObserver = class extends Base {
            constructor(callback) {
                super((entries, instance) => {
                    for (const {target} of entries)
                        calls.set(target, (calls.get(target) || 0) + 1);
                    callback(entries, instance);
                });
            }
            observe(target, ...args) {
                observed.add(target);
                return super.observe(target, ...args);
            }
        };
        window.__p07Observation = (element) => ({
            observed: observed.has(element), callbackCount: calls.get(element) || 0
        });
    })()"""
    marker = '            page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=theme)'
    assert text.count(marker) == 1
    text = text.replace(marker, marker + "\n            page.add_init_script(" + repr(observe) + ")")
    scope={"__name__":"retained_assistant_fixture","assistant_probe":assistant_probe,"__file__":str(source)}
    exec(compile(text,str(source),"exec"),scope)
    scope["run"](args.base_url, args.chrome, args.output)
    return int(any(row["status"]=="FAIL" for row in rows))


if __name__=="__main__":
    sys.exit(main())
