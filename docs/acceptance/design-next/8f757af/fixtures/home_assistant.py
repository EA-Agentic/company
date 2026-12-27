"""Reproduce the exact Home decision and Assistant draft follow-up locally."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright
from smoke_workspace_assistant_browser import PNG
from smoke_workspace_recovery_browser import WORKSPACE, recovery_records, work_summary_fixture
from ux1_responsive_fixtures import MISSION, PROJECT, TASK, install

out = Path(sys.argv[1])
origin = "http://127.0.0.1:5173"
root = f"{origin}/workspaces/{WORKSPACE}"
draft = "Prepare the rollout \u0628\u0631\u0627\u06cc \u062a\u06cc\u0645\nReview the project notes."

def settle(page):
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready")

def geometry(locator):
    return locator.evaluate("""el => {
        const r = el.getBoundingClientRect();
        const samples = [];
        for (const x of [.1,.5,.9]) for (const y of [.1,.5,.9]) {
            const hit = document.elementFromPoint(r.left+r.width*x,r.top+r.height*y);
            samples.push({target:!!hit&&el.contains(hit),occluder:hit&&!el.contains(hit)?[hit.tagName,hit.classList[0]??null]:null});
        }
        return {height:r.height, width:r.width, y:r.y, outline:getComputedStyle(el).outlineWidth,
            visibleSamples:samples.filter(point=>point.target).length,occluders:samples.filter(point=>point.occluder).map(point=>point.occluder),
            direction:getComputedStyle(el).direction};
    }""")

def run_case(browser, width, height, theme, profile):
    row = {"profile":profile,"viewport":[width,height],"theme":theme,"evidence_class":"intercepted_synthetic_reads"}
    page = browser.new_page(viewport={"width":width,"height":height},color_scheme=theme,reduced_motion="reduce")
    page.set_default_timeout(5000)
    page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
    records, failures, writes = recovery_records(), {}, []
    inbox = records["work-inbox"]
    inbox["summary"] = work_summary_fixture(inbox["items"], None)
    install(page,WORKSPACE,records=records,http_errors=failures,workspace_name="Launch Workshop")
    page.on("request", lambda request: writes.append(request.method) if "/api/" in request.url and request.method != "GET" else None)
    if profile == "archived":
        # The workspace row, not the editor flag alone, drives the archived branch.
        page.route("**/api/workspaces",lambda r:r.fulfill(json=[dict(id=WORKSPACE,
            name="Launch Workshop",description="",blueprint_id="fixture-company",
            created_at="2026-01-01T00:00:00Z",archived_at="2026-02-01T00:00:00Z")]))
    try:
        if profile in ("review", "partial", "failed-review"):
            if profile=="partial":
                records["work-inbox"]["next_cursor"]="fixture-remaining"
                records["overview/resources"]["project_preview_truncated"]=True
            if profile=="failed-review":
                failures["reviews"]=503
            page.goto(f"{root}/overview")
            settle(page)
            if profile=="failed-review":
                expect(page.locator(".overview-project-card").first).to_be_visible()
                expect(page.get_by_role("heading",name="2 decisions need review")).to_have_count(0)
                warning=page.get_by_text("Review status is unavailable",exact=True).first
                if not warning.is_visible():
                    page.locator(".overview-activity > summary").press("Enter")
                expect(warning).to_be_visible()
            else:
                focus=page.get_by_role("region",name="Next action")
                expect(focus.get_by_role("heading",name="2 decisions need review")).to_be_visible()
                expect(focus.get_by_text("Review the source notes",exact=True)).to_be_visible()
                expect(focus.get_by_role("link",name="Review task")).to_have_attribute("href",f"/workspaces/{WORKSPACE}/missions/{MISSION}/tasks/{TASK}")
                if profile=="partial":
                    expect(page.get_by_text("This preview uses loaded work.",exact=False)).to_be_visible()
                    expect(page.get_by_text("More work may exist.",exact=False)).to_be_visible()
            if profile == "review":
                summary=page.locator(".overview-work-summary > summary")
                expect(summary.get_by_text("Task breakdown",exact=True)).to_be_visible()
                summary.press("Enter")
                expect(page.locator(".overview-work-summary[open] .work-summary-body")).to_be_visible()
                summary.press("Enter")
                expect(page.locator(".overview-work-summary[open]")).to_have_count(0)
        elif profile=="handoff":
            page.goto(f"{root}/overview")
            settle(page)
            page.get_by_role("textbox",name="Ask the Assistant").fill(draft)
            page.locator(".overview-context > summary").press("Enter")
            page.get_by_label("Project context",exact=True).select_option(PROJECT)
            page.locator('input[type=file]').set_input_files({"name":"launch-fixture.png","mimeType":"image/png","buffer":PNG})
            page.get_by_role("button",name="Continue in Assistant",exact=True).press("Enter")
            box=page.get_by_role("textbox",name="Message the Assistant")
            expect(box).to_have_value(draft)
            expect(page.get_by_label("Project context",exact=True)).to_have_value(PROJECT)
            expect(page.get_by_role("list",name="Draft attachments")).to_contain_text("launch-fixture.png")
            page.get_by_role("button",name="Review agents",exact=True).press("Enter")
            expect(box).to_be_focused()
            assert box.input_value().startswith(draft)
            assert "Which agents are available" in box.input_value()
            row["focused_composer"]=geometry(box)
            assert row["focused_composer"]["visibleSamples"] > 0, row["focused_composer"]
            updated = box.input_value()
            settle(page)
            take = out / "screenshots" / f"followup-{profile}-{theme}-{width}x{height}-draft.png"
            page.screenshot(path=str(take),animations="disabled")
            row["along_journey"]={"file":take.name,"sha256":hashlib.sha256(take.read_bytes()).hexdigest()}
            page.go_back(wait_until="networkidle")
            expect(page.get_by_role("textbox",name="Ask the Assistant")).to_have_value(updated)
            expect(page.locator(".overview-context-selection")).to_contain_text("1 attachment")
            row["draft_preserved_after_return"] = True
        else:
            if profile=="viewer":
                records["capabilities"].update(role="viewer",edit=False,review=False,manage=False)
            page.goto(f"{root}/assistant")
            settle(page)
            expect(page.get_by_role("group",name="Example requests")).to_have_count(0)
            expect(page.get_by_role("link",name="Create a task manually")).to_have_count(0)
            if profile=="archived":
                expect(page.get_by_text("This workspace is archived. Open a saved conversation from History.")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth===document.documentElement.clientWidth")
        assert not writes
        row["status"]="PASS"
    except Exception as error:
        row.update(status="FAIL",error_class=type(error).__name__,observation=str(error)[:600])
    finally:
        settle(page)
        file=out/"screenshots"/f"followup-{profile}-{theme}-{width}x{height}.png"
        page.screenshot(path=str(file),animations="disabled")
        row.update(artifact=file.name,sha256=hashlib.sha256(file.read_bytes()).hexdigest(),write_attempts=len(writes))
        page.close()
    return row

cases=[]
with sync_playwright() as pw, pw.chromium.launch(executable_path="/usr/bin/google-chrome") as browser:
    for color in ("light","dark"):
        for width,height in ((1366,768),(390,844),(320,740),(390,440)):
            for profile in (("review","partial","failed-review","handoff","viewer","archived") if width==390 and height==844 else
                            ("handoff",) if height==440 else ("review","handoff")):
                cases.append(run_case(browser,width,height,color,profile))
                (out/"home-assistant.json").write_text(json.dumps(cases,indent=2)+"\n")
print(dict(Counter(case["status"] for case in cases)))
