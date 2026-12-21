"""Browser rehearsal for a real divergent native configuration tree.

Run from the root with a built web client and Playwright's Chromium.
All data is disposable Local configuration; no model requests or external Git.
"""
from pathlib import Path
from runpy import run_path
import json
import os
import tempfile
from uuid import uuid4

from playwright.sync_api import sync_playwright
from test_config_runtime_activation import checked
from test_skills import close, start

serve_spa = run_path("docs/acceptance/assets/config-journeys/browser.py")["serve"]


def reference(view):
    return {key: view[key] for key in ("schema_version", "workspace_id", "resource_kind",
                                      "resource_id", "revision_id", "revision_number", "content_sha256")}


def prepare(client, wid):
    root = f"/api/workspaces/{wid}"
    repository = root + "/version-control"

    def post(path, **body):
        return checked(client.post(repository + path, json={"request_id": str(uuid4()), **body}))

    def branch(name, source):
        return post("/branches", name=name, source=source["name"], expected_source_generation=source["generation"],
                    expected_source_head=source["head_commit_id"])

    def commit(name, b, entries, message):
        post(f"/branches/{name}/commits", entries=entries, expected_generation=b["generation"],
             expected_head=b["head_commit_id"], message=message)
        return next(x for x in checked(client.get(repository + "/branches"))["items"] if x["name"] == name)

    author = checked(client.post(root + "/organization/agents", json={"name":"Shared reviewer", "role":"Baseline reviewer"}))
    author_id = author["id"]
    versions = []
    for version, role in [(1, "Source reviewer"), (2, "Target reviewer"), (3, None)]:
        versions.append(reference(checked(client.get(root + f"/organization/agents/{author_id}/revisions/{version}"))))
        if role:
            checked(client.put(root + f"/organization/agents/{author_id}", json={"expected_version":version,"role":role}))
    extra = checked(client.post(root + "/organization/agents", json={"name":"Additional reviewer","role":"Reader"}))
    extra_ref = reference(checked(client.get(root + f"/organization/agents/{extra['id']}/revisions/1")))
    post("/initialize")
    main = next(x for x in checked(client.get(repository + "/branches"))["items"] if x["name"] == "main")
    b = commit("baseline", branch("baseline", main), [versions[0]], "Common exact baseline")
    source = commit("source", branch("source", b), [versions[1], extra_ref], "Source with another resource")
    target = commit("target", branch("target", b), [versions[2]], "Target independent change")
    preview = checked(client.get(repository+"/merge-preview", params={"source":"source","target":"target"}))
    assert len(preview["conflicts"]) == 1 and preview["candidate_tree"] is None
    return repository, source, target, versions, extra_ref, preview["conflicts"][0]["path"]


def exercise(browser, width, theme, captures):
    with tempfile.TemporaryDirectory() as directory:
        client, _, wid, _ = start(Path(directory))
        try:
            repository, source, target, versions, extra, path = prepare(client, wid)
            with serve_spa(client.app, Path("apps/web/dist").resolve()) as url:
                page = browser.new_page(viewport={"width":width,"height":844},color_scheme=theme)
                page.add_init_script(f"localStorage.setItem('agentic-company:appearance', '{theme}')")
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(f"{url}/workspaces/{wid}/settings")
                page.get_by_text("Native configuration version control", exact=True).click()
                branch_input=page.locator("label").filter(has_text="Branch").locator("select").first
                branch_input.select_option("source")
                page.get_by_role("button", name="Load additional versioned resources").click()
                selector = page.locator("label").filter(has_text="Extended revision").locator("select")
                option = selector.locator("option").filter(has_text="knowledge.search").first
                selector.select_option(value=option.get_attribute("value"))
                panel = page.get_by_role("region", name="Tool contract", exact=True)
                panel.locator("summary").press("Enter")
                assert "properties" in panel.locator("pre").inner_text()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                captures.mkdir(parents=True, exist_ok=True)
                panel.screenshot(path=str(captures / f"contract-{width}-{theme}.png"))
                selector.select_option(value="")
                assert panel.count() == 0
                page.locator("label").filter(has_text="Merge target").locator("select").select_option("target")
                page.get_by_role("button",name="Preview merge",exact=True).click()
                conflict=page.get_by_role("region",name="Merge conflicts")
                conflict.wait_for()
                assert page.locator("html").get_attribute("data-appearance")==theme
                for ref in versions:
                    assert ref["content_sha256"] in conflict.inner_text()
                assert not page.get_by_role("button",name="Open exact change request").count()
                conflict.scroll_into_view_if_needed()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                captures.mkdir(parents=True,exist_ok=True)
                page.screenshot(path=str(captures/f"conflict-{width}-{theme}.png"))
                page.get_by_role("button",name=f"Stage target revision for {path}",exact=True).press("Enter")
                page.get_by_text("1 unsaved resource change(s).",exact=False).wait_for()
                assert not branch_input.is_enabled()
                assert not page.get_by_role("button",name="Preview merge",exact=True).is_enabled()
                assert next(x for x in checked(client.get(repository+"/branches"))["items"] if x["name"]=="source")==source
                page.get_by_label("Commit message",exact=True).fill("Resolve conflict using exact target version")
                page.get_by_role("button",name="Commit exact tree",exact=True).click()
                page.get_by_text("Recorded. No live configuration was activated.",exact=True).wait_for()
                current=next(x for x in checked(client.get(repository+"/branches"))["items"] if x["name"]=="source")
                assert current["generation"]==source["generation"]+1
                tree=checked(client.get(repository+"/commits/"+current["head_commit_id"]))["tree"]
                assert {r["revision"]["revision_id"] for r in tree["entries"]}=={versions[2]["revision_id"],extra["revision_id"]}
                assert next(x for x in checked(client.get(repository+"/branches"))["items"] if x["name"]=="target")==target
                page.locator("label").filter(has_text="Merge target").locator("select").select_option("target")
                page.get_by_role("button",name="Preview merge",exact=True).click()
                page.get_by_label("Review request reason").wait_for()
                assert not page.get_by_role("region",name="Merge conflicts").count()
                page.get_by_label("Review request reason").fill("Independent review of preserved additional reviewer")
                page.get_by_role("button",name="Open exact change request").click()
                page.get_by_text("Recorded. No live configuration was activated.",exact=True).wait_for()
                item=page.get_by_role("listitem").filter(has_text="source → target").filter(
                    has=page.get_by_role("button",name="Inspect exact candidate"))
                item.get_by_role("button").click()
                page.get_by_role("button",name="Approve exact candidate").wait_for()
                assert not errors,errors
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                recorded=checked(client.get(repository+"/changes"))["items"][0]
                assert recorded["state"]=="open"
                exact_candidate=page.get_by_text(recorded["candidate_tree_sha256"],exact=True).first
                exact_candidate.wait_for()
                exact_candidate.scroll_into_view_if_needed()
                page.screenshot(path=str(captures/f"review-{width}-{theme}.png"))
                page.close()
            return {"width":width,"theme":theme,"conflict_observed":True,"draft_only":True,
                    "source_commit":True,"target_unchanged":True,"new_review_open":True,"approved":False}
        finally:
            close(client)


def main():
    captures=Path(os.environ["CONFIG_CONFLICT_CAPTURE_DIR"])
    cases=[]
    with sync_playwright() as pw, pw.chromium.launch(executable_path=os.environ.get("CHROME_EXECUTABLE")) as browser:
        for width in (320,390,1280):
            for theme in ("light","dark"):
                case=exercise(browser,width,theme,captures)
                cases.append(case)
                print(json.dumps(case),flush=True)
    (captures/"results.json").write_text(json.dumps(cases,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
