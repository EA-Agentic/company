"""Run #293 interaction checks against production components and intercepted browser reads."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from playwright.sync_api import expect, sync_playwright
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records
from ux1_responsive_fixtures import install

def browser_check(page, kind):
    button = page.get_by_role
    field = page.get_by_label
    def resolve(name):
        page.wait_for_function("key=>!!window.fixture.pending[key]",arg=name)
        page.evaluate("key=>window.fixture.pending[key]()",name)
    if kind == "guidance":
        text=button("textbox",name="Example instruction",exact=True)
        for value,hint,status in (
            ("   ","Add 10 more characters","At least 10 characters required"),
            ("123456789 ","Add 1 more character","At least 10 characters required"),
            ("1234567890","Minimum length met","Minimum length met"),
            ("123456789","Add 1 more character","At least 10 characters required"),
        ):
            text.fill(value)
            expect(text).to_have_accessible_description(re.compile("Example context.*"+hint,re.S))
            expect(button("status").filter(has_text=status)).to_have_count(1)
        button("button",name="Other focus").press("Enter")
        expect(button("status")).to_have_count(0)
        text.press("Space")
        expect(button("status").filter(has_text="At least 10")).to_have_count(1)
    if kind == "commands":
        trigger=button("button",name="Open test commands")
        trigger.press("Enter")
        search=button("combobox",name="Find a page or action")
        expect(search).to_be_focused()
        search.fill("Foreign project")
        expect(page.get_by_text("No matching pages or actions.")).to_be_visible()
        search.fill("Allowed project")
        expect(button("option")).to_have_count(1)
        search.fill("Create a task")
        page.evaluate("window.fixture.holdAccess=true")
        search.press("Enter")
        page.wait_for_function("()=>!!window.fixture.pending.access")
        search.fill("Home")
        resolve("access")
        expect(search).to_be_focused()
        assert page.evaluate("window.fixture.navigations.length")==0
        search.fill("Create a task")
        page.evaluate("window.fixture.revoked=true")
        search.press("Enter")
        expect(button("option")).to_have_count(0)
        denied=page.get_by_text("This command is no longer available",exact=False).is_visible()
        assert page.evaluate("window.fixture.navigations.length")==0
        search.press("Escape")
        expect(trigger).to_be_focused()
        assert denied, "Revocation blocks navigation and removes the option, but the access refresh clears its specific denial message."
    if kind == "relationships":
        page.get_by_text("Relationships",exact=True).click()
        button("button",name="Edit relationships").click()
        search=field("Find a task")
        choices=field("Add prerequisite")
        search.fill("late")
        search.press("Enter")
        page.wait_for_function("()=>!!window.fixture.pending.tasks")
        search.fill("fresh")
        resolve("tasks")
        expect(choices).to_be_disabled()
        expect(page.get_by_text("Stale choice",exact=True)).to_have_count(0)
        search.press("Enter")
        expect(choices.locator("option").filter(has_text="Current choice")).to_have_count(1)
        button("button",name=re.compile("Load more .*tasks",re.I)).click()
        page.wait_for_function("()=>!!window.fixture.pending.pagination")
        search.fill("")
        resolve("pagination")
        expect(choices).to_be_disabled()
        expect(page.get_by_text("Stale second page",exact=True)).to_have_count(0)
        search.fill("retry")
        search.press("Enter")
        expect(button("alert").filter(has_text="Fixture list unavailable")).to_be_visible()
        button("button",name="Retry",exact=True).click()
        expect(choices.locator("option").filter(has_text="Current choice")).to_have_count(1)
        expect(page.get_by_text("Saved prerequisite",exact=False).first).to_be_visible()
        expect(button("button",name="Save relationships")).to_be_disabled()
    if kind == "skill":
        page.get_by_text("Propose a new skill or revision",exact=True).click()
        field("Title",exact=True).fill("Review guidance")
        button("textbox",name="Description",exact=True).fill("Check this synthetic result")
        button("textbox",name="Guidance",exact=True).fill("Look at recorded facts and review scope.")
        slug=field("Skill ID",exact=True)
        submit=button("button",name="Propose immutable revision")
        for value,valid in (("9abc",False),("Abc",False),("ab",False),("a-b",True),("a"*64,True)):
            slug.fill(value)
            if valid: expect(submit).to_be_enabled()
            else: expect(submit).to_be_disabled()
        expect(slug).to_have_accessible_description(re.compile("3.64 characters"))
    if kind == "memory":
        search=field("Search memory")
        search.fill("fixture")
        search.press("Enter")
        hits=button("button",name="Preview reference")
        expect(hits).to_have_count(2)
        hits.nth(0).click()
        expect(page.get_by_text("Loading reference for revision 1",exact=False)).to_be_visible()
        hits.nth(1).click()
        resolve("previewfirst")
        expect(page.get_by_text("Loading reference for revision 2",exact=False)).to_be_visible()
        expect(page.get_by_text("Reference preview only",exact=False)).to_have_count(0)
        resolve("previewsecond")
        expect(page.get_by_text("Reference preview only",exact=False)).to_be_visible()
        button("button",name=re.compile("revision 1")).click()
        page.wait_for_function("()=>!!window.fixture.pending.memoryfirst")
        search.fill("updated")
        resolve("memoryfirst")
        expect(page.get_by_text("Detail first",exact=True)).to_have_count(0)
        search.press("Enter")
        button("button",name=re.compile("revision 2")).click()
        resolve("memorysecond")
        expect(page.get_by_text("This memory is no longer available",exact=False)).to_be_visible()
    if kind == "patch":
        tree=field("Patch worktree")
        path=field("Patch file path")
        instruction=field("Patch instruction")
        consent=button("checkbox",name=re.compile("I agree"))
        send=button("button",name="Ask Agent for a patch")
        for locator,value in ((tree,"second"),(path,"src/fixture.py"),(instruction,"Clarify this isolated example")):
            consent.check()
            if locator==tree: tree.select_option(value)
            else: locator.fill(value)
            expect(consent).not_to_be_checked()
            expect(send).to_be_disabled()
        consent.check()
        send.press("Enter")
        page.wait_for_function("()=>!!window.fixture.pending.patch")
        for locator in (tree,path,instruction,consent):
            expect(locator).to_be_disabled()
        assert page.evaluate("window.fixture.patch.length")==1
        assert page.evaluate("window.fixture.patch[0].slice(2)")==["second",["src/fixture.py"],"Clarify this isolated example"]
        resolve("patch")
        expect(page.get_by_text("Fixture stopped before calling provider")).to_be_visible()
    if kind == "model":
        button("button",name=re.compile("Add model")).click()
        name=field("Model name",exact=True)
        identifier=field("Model ID",exact=True)
        submit=button("button",name="Register model")
        name.fill(" x ")
        identifier.fill("   ")
        expect(submit).to_be_disabled()
        identifier.fill(" fixture/provider ")
        expect(submit).to_be_disabled()
        name.fill("  Test model  ")
        submit.click()
        expect(page.get_by_text("Fixture stopped before handing off registration")).to_be_visible()
        expect(name).to_be_disabled()
        button("button",name="Retry same request").click()
        expect(page.get_by_text("Fixture stopped before handing off registration")).to_be_visible()
        page.wait_for_function("()=>window.fixture.models.length===2")
        a,b=page.evaluate("window.fixture.models")
        assert a==b and a["name"]=="Test model" and a["model_id"]=="fixture/provider" and a["expected_connection_version"]==7
    if kind == "disabled":
        expect(button("button",name=re.compile("Add model"))).to_be_disabled()
        expect(button("button",name="Find provider models")).to_be_disabled()

def capacity(page, base, theme):
    page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
    unexpected=install(page,WORKSPACE,records=recovery_records(),workspace_name="Mixed draft fixture")
    root=f"{base}/workspaces/{WORKSPACE}"
    page.goto(root+"/overview",wait_until="networkidle")
    value="\u062e\u0644\u0627\u0635\u0647 SKU-123 "
    home=page.get_by_role("textbox",name="Ask the Assistant")
    def verify(field,counter):
        for remaining in (101,100,1,0):
            field.fill(value + "x"*(5000-remaining-len(value)))
            assert field.evaluate("e=>getComputedStyle(e).direction")=="rtl"
            if remaining==101:
                expect(counter).to_be_hidden()
            else:
                expect(counter).to_be_visible()
                expect(counter).to_have_text("Character limit reached" if remaining==0 else f"{remaining} character{'s' if remaining!=1 else ''} left")
                assert counter.get_attribute("id") in field.get_attribute("aria-describedby").split()
    verify(home,page.locator("#overview-capacity"))
    page.get_by_role("button",name="Continue in Assistant",exact=True).press("Enter")
    text=page.get_by_role("textbox",name="Message the Assistant")
    expect(text).to_have_value(value+"x"*(5000-len(value)))
    verify(text,page.locator("#assistant-capacity"))
    page.go_back(wait_until="networkidle")
    expect(home).to_have_value(value+"x"*(5000-len(value)))
    expect(page.locator("#overview-capacity")).to_have_text("Character limit reached")
    assert not [item for item in unexpected if not isinstance(item,str) or not item.startswith("/")], unexpected

def main(args):
    with TemporaryDirectory() as work, sync_playwright() as pw:
        d=Path(work)
        web=Path("apps/web").resolve()
        source=(Path(__file__).parent/"interaction_fixture.jsx").read_text().replace("__WEB__",str(web))
        jsx=d/"fixture.jsx"
        js=d/"fixture.js"
        jsx.write_text(source)
        subprocess.run([str(web/"node_modules/.bin/esbuild"),str(jsx),"--bundle","--jsx=automatic","--loader:.woff2=dataurl",
                        "--outfile="+str(js)],cwd=web,env={**os.environ,"NODE_PATH":str(web/"node_modules")},check=True)
        results=[]
        with pw.chromium.launch(executable_path=args.chrome) as browser:
            for profile in ("guidance","commands","relationships","skill","memory","patch","model","disabled","capacity-light","capacity-dark"):
                theme="dark" if profile.endswith("-dark") else "light"
                page=browser.new_page(viewport={"width":390,"height":844},color_scheme=theme,service_workers="block")
                page.set_default_timeout(10000)
                errors=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.route("**/*",lambda r:r.continue_() if r.request.method=="GET" and r.request.url.startswith(args.base+"/") else r.abort())
                row={"case":profile,"profile":"intercepted","viewport":[390,844],"theme":theme}
                try:
                    if profile.startswith("capacity"):
                        capacity(page,args.base,theme)
                    else:
                        page.goto(args.base+"/__p07_build")
                        page.set_content('<html class="agentic-company-ui" data-appearance="light"><body><main id="root"></main></body></html>')
                        page.add_script_tag(path=str(js))
                        page.add_style_tag(path=str(js.with_suffix(".css")))
                        page.evaluate("kind=>mountFixture(kind)",profile)
                        browser_check(page,profile)
                    assert not errors,errors
                    row["status"]="PASS"
                except Exception as error:
                    row.update(status="FAIL",error_class=type(error).__name__,observation=str(error)[:750])
                file="interaction-"+profile+".png"
                try:
                    page.screenshot(path=str(args.out/"screenshots"/file),animations="disabled",timeout=20000)
                    row["artifact"]=file
                except Exception as error:
                    row["capture_error"]=type(error).__name__
                page.close()
                results.append(row)
                (args.out/"interactions.json").write_text(json.dumps(results,indent=2)+"\n")
        return int(any(row["status"]=="FAIL" for row in results))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--chrome",default="/usr/bin/google-chrome")
    parser.add_argument("--base",default="http://127.0.0.1:5173")
    raise SystemExit(main(parser.parse_args()))
