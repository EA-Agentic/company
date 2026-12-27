"""Read-only comparison, provenance and approval boundary checks for DSN-06-05."""
import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from smoke_workspace_recovery_browser import WORKSPACE, preview_origin, recovery_records
from ux1_responsive_fixtures import install

CHANGE = "00000000-0000-4000-8000-000000000221"
PATH = f"skill-improvements/{CHANGE}"


def comparison():
    def result(index, choice):
        return dict(turn=dict(id=str(index), state="completed", conversation_id=CHANGE),
                    outcomes={"missing_source": choice}, checks={"missing_source": bool(index)}, score=index)

    return dict(id=CHANGE, slug="source-review", state="ready", base_version=3, latest_skill_version=3,
                before="Summarize the supplied text.", after="Ask for evidence when a source is missing.",
                reason="Handle missing evidence.", candidate_sha256="b"*64, review_sha256="c"*64,
                suite_pinned=True, evaluation=dict(
                    scenarios={"missing_source": "A requested source is absent."},
                    expected={"missing_source": "request_evidence"}, case_count=1,
                    policy="writing-research-v1", suite_sha256="a"*64, improved=True, comparable=True,
                    baseline=result(0, "answer_with_citation"), candidate=result(1, "request_evidence")))


def check(browser, base, theme, width, output):
    page = browser.new_page(viewport={"width": width, "height": 844}, color_scheme=theme)
    page.add_init_script(f"localStorage.setItem('agentic-company:appearance','{theme}')")
    records = recovery_records()
    records["capabilities"]["manage"] = True
    records[PATH] = comparison()
    unexpected = install(page, WORKSPACE, records=records, workspace_name="Skill review workshop")
    url = f"{base}/workspaces/{WORKSPACE}/reviews/improvements/{CHANGE}"
    page.goto(url, wait_until="networkidle")
    card = page.locator(".skill-improvement-detail")
    expect(card).to_contain_text("1 of 1 case passed")
    expect(card).to_contain_text("Request evidence · Passed")
    expect(card).to_contain_text("Answer with citation · Failed")
    page.get_by_text("Revision fingerprints", exact=True).press("Enter")
    expect(card.get_by_text("b"*64, exact=True)).to_be_visible()
    stage = card.get_by_role("button", name="Stage evaluated configuration change")
    activate = card.get_by_role("button", name="Activate Skill revision")
    expect(stage).to_be_disabled()
    expect(activate).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if output:
        page.screenshot(path=output / f"comparison-{theme}-{width}.png", full_page=True)
    for case in ("missing", "incomparable", "unscored", "no-count", "mismatch", "pending", "legacy", "stale"):
        item = comparison()
        result = item["evaluation"]
        if case == "missing":
            result["candidate"]["outcomes"] = None
        elif case == "incomparable":
            result["comparable"] = False
        elif case == "unscored":
            result["candidate"]["checks"] = {}
        elif case == "no-count":
            del result["case_count"]
        elif case == "mismatch":
            result["candidate"]["outcomes"]["missing_source"] = "answer_with_citation"
        elif case == "pending":
            result["candidate"]["turn"]["state"] = "unknown"
            result["candidate"]["checks"] = None
        elif case == "legacy":
            item["suite_pinned"] = False
        else:
            item = dict(id=CHANGE, slug="source-review", state="source_changed")
        records[PATH] = item
        page.reload(wait_until="networkidle")
        expect(card).to_be_visible()
        expect(stage).to_have_count(0)
        if case == "legacy":
            expect(activate).to_be_disabled()
            continue
        expect(activate).to_have_count(0)
        if case == "stale":
            expect(card).not_to_contain_text("b"*64)
            continue
        expect(card.get_by_role("alert")).to_contain_text("incomplete or inconsistent")
        if case in ("missing", "unscored", "mismatch", "pending"):
            expect(card).to_contain_text("Not scored")
        if case == "no-count":
            expect(card.get_by_text("Score unavailable")).to_have_count(2)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    records["capabilities"]["manage"] = False
    records[PATH] = comparison()
    page.reload(wait_until="networkidle")
    expect(page.get_by_text("Workspace administrator access is required.")).to_be_visible()
    expect(card).to_have_count(0)
    assert not unexpected, unexpected
    page.close()
    print(theme, width, "PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:5173")
    parser.add_argument("--chrome")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    preview_origin(args.base_url)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw, pw.chromium.launch(executable_path=args.chrome) as browser:
        for appearance in ("light", "dark"):
            for size in (390, 1366):
                check(browser, args.base_url.rstrip("/"), appearance, size, args.output)
