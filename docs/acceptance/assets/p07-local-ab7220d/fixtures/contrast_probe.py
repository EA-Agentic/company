"""Measure selected computed text pairs where a flat background can be established."""
import json
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import MISSION, install

out=Path(sys.argv[1])
origin="http://127.0.0.1:5173"
cases=[]
with sync_playwright() as pw,pw.chromium.launch(executable_path="/usr/bin/google-chrome") as browser:
    for theme in ("light","dark"):
        for width in (390,1440):
            page=browser.new_page(viewport={"width":width,"height":900},color_scheme=theme)
            page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
            install(page,WORKSPACE,records=recovery_records())
            for route,selectors in (("knowledge",(".knowledge-intro","form > label","h1")),
                (f"missions/{MISSION}",(".ux-graph-node > strong",".ux-graph-node > span",
                                        ".task-dependency-note",".task-title-link"))):
                page.goto(f"{origin}/workspaces/{WORKSPACE}/{route}",wait_until="networkidle")
                for selector in selectors:
                    row={"route":route.split("/")[0],"theme":theme,"width":width,"selector":selector}
                    target=page.locator(selector).first
                    if not target.is_visible():
                        row.update(status="NOT_RUN",reason="Target not visible in this fixture profile.")
                    else:
                        target.evaluate("el=>el.scrollIntoView({block:'center',inline:'nearest'})")
                        row.update(target.evaluate(r"""el=>{
                            const parse=s=>{ const x=s.match(/rgba?\((.*?)\)/);
                              return x ? x[1].split(',').map(Number) : null; };
                            const blend=(a,b)=>{ const f=a.length===4?a[3]:1;
                              return a.slice(0,3).map((v,i)=>v*f+b[i]*(1-f)); };
                            const lum=rgb=>rgb.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4)
                              .reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);
                            const b=el.getBoundingClientRect();
                            const x=Math.min(innerWidth-1,b.left+b.width/2);
                            const y=Math.min(innerHeight-1,b.top+b.height/2);
                            const top=document.elementFromPoint(x,y);
                            if(!top||!el.contains(top))return {status:"BLOCKED",reason:"Overlap at sample point"};
                            const layers=[];
                            for(let item=el;item;item=item.parentElement) {
                              const s=getComputedStyle(item);
                              if(s.backgroundImage!=="none"||Number(s.opacity)!==1||s.mixBlendMode!=="normal")
                                return {status:"BLOCKED",reason:"Nonflat composited background"};
                              const c=parse(s.backgroundColor);
                              if(!c) return {status:"BLOCKED",reason:"Unresolved background color"};
                              layers.push(c);
                              if(c.length===3||c[3]===1)break;
                            }
                            if(!layers.some(c=>c.length===3||c[3]===1))
                              return {status:"BLOCKED",reason:"No opaque background ancestor"};
                            const bg=layers.reverse().reduce((prior,c)=>blend(c,prior),[255,255,255]);
                            const style=getComputedStyle(el), ink=parse(style.color);
                            if(!ink)return {status:"BLOCKED",reason:"Unresolved foreground color"};
                            const fg=blend(ink,bg),a=lum(fg),bLum=lum(bg);
                            const size=Number.parseFloat(style.fontSize), bold=Number(style.fontWeight)>=700;
                            const minimum=size>=24||(bold&&size>=18.67)?3:4.5;
                            const ratio=(Math.max(a,bLum)+.05)/(Math.min(a,bLum)+.05);
                            return {status:ratio>=minimum?"PASS":"FAIL",ratio:Number(ratio.toFixed(3)),minimum};
                        }"""))
                    cases.append(row)
            page.close()
(out/"contrast-probe.json").write_text(json.dumps(cases,indent=2)+"\n")
print({k:sum(r["status"]==k for r in cases) for k in ("PASS","FAIL","BLOCKED","NOT_RUN")})
