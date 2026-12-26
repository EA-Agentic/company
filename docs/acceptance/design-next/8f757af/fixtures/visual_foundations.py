"""Measure actual P07 typography, motion, contrast and focus against browser fixtures."""
from collections import Counter
import json
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import MISSION, install

out = Path(sys.argv[1])
root = f"http://127.0.0.1:5173/workspaces/{WORKSPACE}"
read_style = """
el => {
  const rgba = color => {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 1;
    const context = canvas.getContext('2d',{willReadFrequently:true});
    context.fillStyle = color;
    context.fillRect(0,0,1,1);
    return [...context.getImageData(0,0,1,1).data];
  };
  const over = (top,bottom) => top.slice(0,3).map((v,i)=>v*(top[3]/255)+bottom[i]*(1-top[3]/255));
  const luma = rgb => rgb.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4)
    .reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);
  const contrast = (fg,bg) => {
    const a=luma(over(fg,bg)), b=luma(bg);
    return Number(((Math.max(a,b)+.05)/(Math.min(a,b)+.05)).toFixed(3));
  };
  const background = node => {
    const layers=[];
    for (let item = node; item; item = item.parentElement) {
      const current=getComputedStyle(item);
      if (current.backgroundImage!=='none'||Number(current.opacity)!==1||current.mixBlendMode!=='normal') return null;
      const color=rgba(current.backgroundColor);
      layers.unshift(color);
      if(color[3]===255) return layers.reduce((base,layer)=>over(layer,base),[255,255,255,255]);
    }
    return null;
  };
  const style=getComputedStyle(el), rectangle=el.getBoundingClientRect();
  const base=background(el), parent=background(el.parentElement), viewport=document.documentElement;
  const x = Math.min(innerWidth-1, Math.max(0,rectangle.left+rectangle.width/2));
  const y = Math.min(innerHeight-1, Math.max(0,rectangle.top+Math.min(rectangle.height/2,20)));
  const atPoint=document.elementFromPoint(x,y);
  const size=Number.parseFloat(style.fontSize), bold=Number(style.fontWeight)>=700;
  return {appearance:viewport.dataset.appearance,density:viewport.dataset.density,overflow:viewport.scrollWidth-viewport.clientWidth,
    fontSize:size,fontFamily:style.fontFamily, transition:style.transitionDuration, reducedMotion:matchMedia('(prefers-reduced-motion: reduce)').matches,
    minimumText:size>=24||(bold&&size>=18.67)?3:4.5,textRatio:base?contrast(rgba(style.color),base):null,
    outlinePx:Number.parseFloat(style.outlineWidth),focusRatio:parent?contrast(rgba(style.outlineColor),parent):null,
    borderRatio:parent?contrast(rgba(style.borderTopColor),parent):null,
    hasBorder:Number.parseFloat(style.borderTopWidth)>0,
    focused:el===document.activeElement, focusVisible:el.matches(':focus-visible'),visiblePoint:!!atPoint&&el.contains(atPoint),
    width:rectangle.width,height:rectangle.height};
}
"""
rows=[]
with sync_playwright() as pw, pw.chromium.launch(executable_path="/usr/bin/google-chrome") as browser:
    for color in ("light","dark"):
        for density in ("comfortable","compact"):
            for width in (320,390,1366):
                page = browser.new_page(viewport={"width":width,"height":844},color_scheme=color,reduced_motion="reduce")
                page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{color}');"
                                     f"localStorage.setItem('agentic-company:density','{density}')")
                font_aborts = []
                def disable_font(route):
                    if route.request.resource_type == "font":
                        font_aborts.append(1)
                        route.abort()
                    else:
                        route.fallback()
                page.route("**/*",disable_font)
                install(page,WORKSPACE,records=recovery_records(),workspace_name="Launch Workshop")
                for route,selector,primary in (
                    ("overview",".overview-focus a",True),
                    ("assistant","#assistant-message",True),
                    ("tasks",".work-inbox-filters input[type=search]",True),
                    (f"missions/{MISSION}",".ux-graph-node > strong",False),
                ):
                    row={"route":route.split("/")[0],"width":width,"theme":color,"density":density,
                         "fixture":"intercepted","font_policy":"Block font files for accessible fallback",
                         "font_requests_blocked":0}
                    try:
                        font_aborts.clear()
                        page.goto(f"{root}/{route}",wait_until="networkidle",timeout=12000)
                        page.evaluate("document.fonts.ready")
                        target=page.locator(selector).first
                        if not primary and not target.is_visible():
                            row.update(status="NOT_RUN",observation="Graph is not visible at this viewport; no node pair sampled.")
                        else:
                            expect(target).to_be_visible(timeout=5000)
                            target.scroll_into_view_if_needed()
                            if primary:
                                page.keyboard.press("Tab")
                                target.focus()
                            metrics=target.evaluate(read_style)
                            row.update(metrics)
                            checks={"appearance":metrics["appearance"]==color,"density":metrics["density"]==density,
                                    "reflow":metrics["overflow"]==0,"motion":metrics["reducedMotion"] and metrics["transition"] in ("0s","0.001s"),
                                    "text":None if metrics["textRatio"] is None else metrics["textRatio"]>=metrics["minimumText"]}
                            if primary:
                                checks["focus_visible"]=metrics["focused"] and metrics["focusVisible"] and metrics["outlinePx"]>=2 and metrics["visiblePoint"]
                                checks["focus_ratio"]=None if metrics["focusRatio"] is None else metrics["focusRatio"]>=3
                            row["checks"]=checks
                            row["status"]="FAIL" if False in checks.values() else "PARTIAL" if None in checks.values() else "PASS"
                    except Exception as error:
                        row.update(status="FAIL",error_class=type(error).__name__,observation=str(error)[:450])
                    row["font_requests_blocked"]=len(font_aborts)
                    rows.append(row)
                    (out/"visual-foundations.json").write_text(json.dumps(rows,indent=2)+"\n")
                page.close()
print(dict(Counter(row["status"] for row in rows)))
