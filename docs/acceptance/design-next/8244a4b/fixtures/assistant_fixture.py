"""Preserve original Assistant assertions and capture the failing short viewport."""
from pathlib import Path
import sys

source = Path("scripts/smoke_workspace_assistant_browser.py")
anchor = '                expect(send).to_be_in_viewport(ratio=1)'
trace = '''                try:
                    expect(send).to_be_in_viewport(ratio=1)
                except AssertionError:
                    if evidence_dir:
                        data = send.evaluate("""el => {
                            const points = [];
                            for(let node=el; node && points.length<16; node=node.parentElement){
                                const style=getComputedStyle(node), box=node.getBoundingClientRect();
                                points.push({className:typeof node.className==='string'?node.className:'',
                                  top:box.top,bottom:box.bottom,height:box.height,display:style.display,
                                  position:style.position,overflowY:style.overflowY,scrollTop:node.scrollTop,
                                  scrollHeight:node.scrollHeight,clientHeight:node.clientHeight});
                            }
                            return {path: location.pathname, height: innerHeight, width: innerWidth, points,
                              active: document.activeElement.getAttribute('aria-label') || document.activeElement.className,
                              windowY: scrollY, documentScrollHeight: document.documentElement.scrollHeight};
                        }""")
                        (evidence_dir / "assistant-390x440-failure.json").write_text(json.dumps(data,indent=2)+"\\n")
                        page.screenshot(path=evidence_dir / "assistant-390x440-failure.png")
                    raise'''
text = source.read_text()
assert text.count(anchor) == 1
sys.argv[0] = str(source)
exec(compile(text.replace(anchor,trace),str(source),"exec"),{"__name__":"__main__","__file__":str(source)})
