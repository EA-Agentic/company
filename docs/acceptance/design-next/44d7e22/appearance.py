from playwright.sync_api import sync_playwright,expect
from ux1_responsive_fixtures import install,STAMP
from smoke_workspace_recovery_browser import WORKSPACE,recovery_records
import json
out=[]
with sync_playwright() as pw:
 with pw.chromium.launch(executable_path='/tmp/chromium') as b:
  for theme in ['light','dark']:
   for density in ['comfortable','compact']:
    for w in [390,1366]:
     p=b.new_page(viewport={'width':w,'height':844},color_scheme=theme,reduced_motion='reduce')
     p.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}'); localStorage.setItem('agentic-company:density','{density}')")
     install(p,WORKSPACE,records=recovery_records(),workspace_name="Design rehearsal workspace")
     p.route('**/api/workspaces',lambda r:r.fulfill(json=[dict(id=WORKSPACE,name='Design rehearsal workspace',description='',blueprint_id='fixture-company',created_at=STAMP)]))
     for route,selector in [('overview','.overview-focus a'),('assistant','#assistant-message'),('tasks','.work-inbox-overview')]:
      p.goto(f'http://127.0.0.1:5185/workspaces/{WORKSPACE}/{route}',wait_until='networkidle')
      if route=='tasks':selector='main h1'
      e=p.locator(selector).first
      e.wait_for(timeout=5000)
      data=e.evaluate("""el=>{const s=getComputedStyle(el),r=document.documentElement;return [r.dataset.appearance,r.dataset.density,r.scrollWidth-r.clientWidth,s.fontSize,s.color,s.transitionDuration]}""")
      assert data[:3]==[theme,density,0], data
      if route=='assistant':
       e.fill('Brief \u0628\u0631\u0627\u06cc \u0633\u06cc\u0633\u062a\u0645 '+('abc'*30))
       p.get_by_role('button',name='Review agents').click()
       expect(e).to_be_focused(timeout=3000)
       assert e.input_value().startswith('Brief \u0628\u0631\u0627\u06cc \u0633\u06cc\u0633\u062a\u0645') and e.evaluate('el=>el===document.activeElement')
       assert p.evaluate("document.documentElement.scrollWidth===document.documentElement.clientWidth")
      out.append([route,w,*data])
      print(out[-1],flush=True)
     p.close()
json.dump(out,open('/tmp/density.json','w'))
