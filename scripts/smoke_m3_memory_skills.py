"""UX-20 production SPA fixture. Intercept every API call. No live model or persistence."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

from smoke_workspace_recovery_browser import WORKSPACE, preview_origin, recovery_records
from ux1_responsive_fixtures import install

NOTE = "00000000-0000-4000-8000-000000007700"
SLUG = "inventory"
LONG = "SKU" * 75 + " \u062f\u0647"
ROOT = f"/api/workspaces/{WORKSPACE}/"


def revision(number):
    manifest = dict(slug=SLUG, scope="conversation", title="Inventory check",
                    description="Verify a catalog reference.", mode="advisory_prompt",
                    instructions=f"Version {number}: Check " + LONG)
    return dict(id=f"00000000-0000-4000-8000-{number:012}", version=number, workspace_id=WORKSPACE,
                slug=SLUG, manifest=manifest, evaluation_state="schema_valid",
                evaluation={"functional_evaluation": "not_run"},
                content_sha256=hashlib.sha256(json.dumps(manifest).encode()).hexdigest())


def check(browser, base, output, width, height, theme):
    case = f"{width}-{theme}"
    records = recovery_records()
    records["capabilities"].update(edit=True, manage=True, operations=[
        dict(method="POST", route=ROOT + "context-preview"),
        dict(method="DELETE", route=ROOT + "memory/{record_id}"),
        dict(method="POST", route=ROOT + "skills/{slug}/activate")])
    note = dict(id=NOTE, workspace_id=WORKSPACE, kind="fact", visibility="private", version=8,
                revision=2, current_revision=2, content=LONG, owner_is_current_user=True,
                content_sha256="b" * 64, confidence_basis="self_reported", source_kind="user_note",
                status="active", expires_at=None, expired=False)
    first, second = revision(1), revision(2)
    skill = dict(slug=SLUG, generation=4, active=True, revision_id=second["id"],
                 latest_version=2, latest_sha256=second["content_sha256"],
                 active_version=2, active_sha256=second["content_sha256"])
    key = f"skills/{SLUG}"
    records.update({"memory": dict(items=[note], next_cursor=None), f"memory/{NOTE}": note,
                    f"memory/{NOTE}/revisions/1": dict(note, revision=1, expired=True,
                        source_unavailable=True, content="Hidden source sample"),
                    "skills": [skill], key + "/revisions": [second, first], key + "/history": [],
                    f"version-control/{key}/revisions": dict(items=[], next_before_version=None)})
    context = browser.new_context(viewport=dict(width=width, height=height), color_scheme=theme,
                                  service_workers="block")
    page = context.new_page()
    page.set_default_timeout(6000)
    errors = install(page, WORKSPACE, records=records, workspace_name="Inventory")
    page.on("pageerror", lambda e: errors.append(str(e)))
    deletes, activations = [], []
    mode = "active"
    delayed = []
    example = "\u0633\u0644\u0627\u0645 sample"
    hit = dict(record_id=NOTE, kind="fact", revision=2, content_sha256=note["content_sha256"],
               confidence_basis=note["confidence_basis"], visibility="private",
               start=0, end=len(example), quote=example, snippet=example)

    def intercept(route):
        req = route.request
        url = urlparse(req.url)
        if req.method == "GET" and mode == "archived" and url.path == "/api/workspaces":
            return route.fulfill(json=[dict(id=WORKSPACE, name="Inventory", blueprint_id="fixture-company",
                created_at="2026-01-01T10:00:00Z", archived_at="2026-01-02T10:00:00Z")])
        if req.method == "GET" and url.path == ROOT + "memory/search":
            if url.query == "q=delayed":
                delayed.append(route)
                return
            return route.fulfill(json=dict(items=[hit]))
        if req.method == "POST" and url.path == ROOT + "context-preview":
            assert req.post_data_json["memory"][0]["record_id"] == NOTE
            return route.fulfill(json=dict(items=[dict(hit, kind="memory_note", text=example)],
                utf8_bytes=len(example.encode()), sha256="d" * 64, model_context_granted=False))
        if req.method == "DELETE" and url.path == ROOT + "memory/" + NOTE:
            deletes.append(url.query)
            if len(deletes) == 1:
                return route.fulfill(status=409, json=dict(detail="Stale memory"))
            records["memory"]["items"] = []
            return route.fulfill(status=204)
        if req.method == "POST" and url.path == ROOT + key + "/activate":
            activations.append(req.post_data_json)
            skill["generation"] += 1
            if len(activations) == 1:
                return route.fulfill(status=409, json=dict(detail="Stale activation"))
            skill.update(active_version=1, active_sha256=first["content_sha256"], revision_id=first["id"])
            return route.fulfill(json=skill)
        route.fallback()

    page.route("**/api/**", intercept)
    root = f"{base}/workspaces/{WORKSPACE}"
    button = lambda name: page.get_by_role("button", name=name, exact=True)

    def capture(name):
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (name, case)
        page.screenshot(path=output / f"{case}-{name}.png")

    def memory():
        page.goto(root + "/knowledge")
        button("Memory").press("Enter")
        item = button("Recorded fact · v2 · Only you")
        item.press("Enter")
        expect(page.get_by_role("heading", name="Recorded fact · revision 2 of 2")).to_be_focused()
        return item

    try:
        item = memory()
        forget = button("Forget and delete revisions")
        capture("note")
        search = page.get_by_label("Search memory", exact=True)
        search.fill("delayed")
        with page.expect_request("**/memory/search?q=delayed"):
            search.press("Enter")
        expect(page.get_by_text("Searching memories…")).to_be_visible()
        search.fill(example)
        expect(search).to_have_css("direction", "rtl")
        expect(page.get_by_text("Searching memories…")).to_have_count(0)
        delayed.pop().fulfill(json=dict(items=[]))
        search.press("Enter")
        expect(page.get_by_text("1 match shown", exact=True)).to_be_visible()
        button("Preview reference").click()
        preview = page.locator(".memory-panel pre").filter(has_text=example)
        expect(preview).to_have_css("direction", "rtl")
        search.fill("changed")
        expect(preview).to_have_count(0)
        expect(button("Preview reference")).to_have_count(0)
        search.press("Enter")
        button("Clear memory search").press("Enter")
        expect(search).to_be_focused()
        expect(search).to_have_value("")
        expect(button("Preview reference")).to_have_count(0)
        button("＋ New memory").click()
        access = page.get_by_role("combobox", name="Access", exact=True)
        expect(access).to_have_value("private")
        access.select_option("workspace")
        expect(button("Save memory")).to_be_disabled()
        page.get_by_label("I approve sharing this memory", exact=False).check()
        button("Cancel").click()
        button("＋ New memory").click()
        expect(access).to_have_value("private")
        button("Cancel").click()
        page.get_by_role("combobox", name="View revision").select_option("1")
        expect(page.get_by_text("Expired memories are excluded from search.")).to_be_visible()
        expect(page.get_by_text("Hidden source sample")).to_have_count(0)
        expect(forget).to_have_count(0)
        button("Back to memories").press("Enter")
        expect(item).to_be_focused()
        item.press("Enter")
        forget.press("Enter")
        expect(page.get_by_role("dialog")).to_contain_text("private memory in this workspace")
        capture("confirm")
        page.keyboard.press("Escape")
        expect(forget).to_be_focused()
        assert not deletes
        forget.press("Enter")
        button("Delete all revisions").press("Enter")
        expect(page.get_by_text("This memory changed.", exact=False)).to_be_visible()
        expect(page.get_by_role("heading", name="Saved memories")).to_be_focused()
        capture("stale")
        page.locator(".memory-toolbar").get_by_role("button", name="Refresh").click()
        item.press("Enter")
        forget.press("Enter")
        button("Delete all revisions").press("Enter")
        expect(page.get_by_text("Memory and its stored revisions deleted.")).to_be_visible()
        expect(page.get_by_text("No memories saved yet")).to_be_visible()
        assert deletes == ["expected_version=8"] * 2
        records["memory"]["items"] = [note]
        page.goto(root + "/team")
        button("Skills").press("Enter")
        choose = page.get_by_role("combobox", name="Review skill")
        choose.select_option(SLUG)
        select = page.get_by_label("Skill revision", exact=True)
        select.select_option(first["id"])
        compare = page.get_by_role("heading", name="Compare active v2 with selected v1")
        expect(compare).to_be_visible()
        expect(page.get_by_text("This check does not evaluate behavior.", exact=False)).to_be_visible()
        compare.scroll_into_view_if_needed()
        capture("compare")
        proposal = page.locator(".skill-propose summary")
        proposal.click()
        guidance = page.get_by_role("textbox", name="Guidance", exact=True)
        guidance.fill("  " + example + "  ")
        expect(guidance).to_have_css("direction", "rtl")
        expect(guidance).to_have_accessible_description("Add 9 more characters (minimum 20 after trimming spaces).")
        guidance.fill("a" * 20)
        expect(guidance).to_have_css("direction", "ltr")
        expect(guidance).to_have_accessible_description("Minimum length met (20 characters).")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        guidance.fill("")
        proposal.click()
        restore = button("Restore reviewed revision v1")
        restore.press("Enter")
        expect(page.get_by_text("This skill changed.", exact=False)).to_be_focused()
        expect(restore).to_have_count(0)
        capture("conflict")
        records[key + "/revisions"] = [first]
        button("Refresh skill revisions").click()
        expect(page.get_by_text("The active revision is unavailable.", exact=False)).to_be_visible()
        expect(button("Activate reviewed revision")).to_be_disabled()
        records[key + "/revisions"] = [second, first]
        button("Refresh skill revisions").click()
        restore.press("Enter")
        expect(page.get_by_text("This revision is active.")).to_be_visible()
        assert activations == [dict(revision_id=first["id"], content_sha256=first["content_sha256"],
                                    expected_generation=g, confirm=True) for g in [4, 5]]
        for mode in ("archived", "viewer"):
            if mode == "viewer":
                records["capabilities"].update(edit=False, manage=False, review=False, operations=[], role="viewer")
            memory()
            expect(forget).to_have_count(0)
            expect(page.get_by_label("Correct memory")).to_have_count(0)
            page.goto(root + "/team#skills")
            choose.select_option(SLUG)
            select.select_option(second["id"])
            expect(page.get_by_role("heading", name="Compare active v1 with selected v2")).to_be_visible()
            expect(button("Activate reviewed revision")).to_have_count(0)
            expect(button("Deactivate")).to_have_count(0)
            capture(mode)
        assert not errors and len(deletes) == len(activations) == 2, errors
        print(case, "PASS", flush=True)
        return dict(width=width, height=height, theme=theme, status="PASS", forwarded_writes=0,
                    intercepted_deletes=len(deletes), intercepted_activations=len(activations))
    finally:
        context.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--chrome")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    preview_origin(args.base_url)
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chrome)
        cases = [check(browser, args.base_url.rstrip("/"), args.output, w, h, theme)
                 for w, h in ((320, 740), (390, 844), (1366, 768)) for theme in ("light", "dark")]
        browser.close()
        (args.output / "memory-skills.json").write_text(json.dumps(cases, indent=2) + "\n")
