"""Exercise private registry Settings with a disposable local API and built SPA.

Set PYTHONPATH to apps/api:scripts:apps/api/tests, build apps/web and use an
installed Chromium executable. This local confirmation test is separate from
the independent authorized OIDC reviewer API regression.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import zipfile
import io
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright,expect
from acceptance_spa import serve
from agentic_company.main import create_app
from test_config_runtime_activation import checked, published
from test_skills import MANIFEST, evaluate, propose
from test_m6_registry_api import _agent_skill_zip
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--dist", type=Path, default=Path("apps/web/dist"))
parser.add_argument("--chrome", default="/usr/bin/google-chrome")
args = parser.parse_args()
with TemporaryDirectory() as t:
    app=create_app(f"sqlite:///{t}/registry.db")
    with TestClient(app) as client:
        wid=checked(client.post("/api/workspaces",json={"name":"Private Registry smoke","blueprint_id":"blank"}))["id"]
        root=f"/api/workspaces/{wid}"
        repo,skills=root+"/version-control",root+"/skills"
        def post(path,**body):
            return checked(client.post(path,json={"request_id":str(uuid4()),**body}))
        post(repo+"/initialize")
        rev=checked(propose(client,skills,{**MANIFEST,"slug":"incident-diagnosis"}))
        checked(evaluate(client,skills,rev))
        agent=checked(client.post(root+"/organization/agents",json={"name":"Researcher","role":"Evidence reviewer","skills":[rev["slug"]]}))
        revision=checked(client.get(root+"/organization/agents/"+agent["id"]+"/revisions/1"))
        ref={k:revision[k] for k in ("schema_version","resource_kind","workspace_id","resource_id","revision_id","revision_number","content_sha256")}
        post(repo+"/branches",name="install-here",source="main",expected_source_generation=1,expected_source_head=None)
        release=published(client,repo,wid,"catalog",[rev],[ref])
        with serve(app,args.dist) as base, sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=args.chrome)
            page=browser.new_page(viewport={"width":390,"height":844},accept_downloads=True)
            page.set_default_timeout(10000)
            errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
            page.goto(base+f"/workspaces/{wid}/settings")
            page.locator("details#version-control > summary").click()
            page.locator("summary").get_by_text("Private registry",exact=True).click()
            reg=page.locator(".workspace-registry")
            button=lambda n: reg.get_by_role("button",name=n,exact=True)
            button("Load or refresh registry").click()
            button("Inspect catalog").click()
            reg.get_by_label("Researcher · agent · v1").check()
            reg.get_by_label("Target branch").select_option("install-here")
            button("Preview installation").click()
            expect(reg.get_by_text("Includes 1 additional dependencies.",exact=False)).to_be_visible()
            assert reg.get_by_text("skills/incident-diagnosis.json",exact=True).count()>0
            button("Confirm exact branch change").click()
            expect(reg.get_by_text("Branch change recorded.",exact=False)).to_be_visible()
            branch=next(b for b in checked(client.get(repo+"/branches"))["items"] if b["name"]=="install-here")
            commit=checked(client.get(repo+"/commits/"+branch["head_commit_id"]))
            assert {x["path"] for x in commit["tree"]["entries"]}=={f"agents/{agent['id']}.json","skills/incident-diagnosis.json"}
            print("Selected transitive install confirmed on native branch",flush=True)
            reg.get_by_label("Archive format").select_option("agent_skills")
            raw=_agent_skill_zip("package-smoke",MANIFEST["instructions"])
            reg.get_by_label("Skill archive").set_input_files({"name":"package-smoke.zip","mimeType":"application/zip","buffer":raw})
            button("Quarantine selected archive").click()
            expect(reg.get_by_text("Package quarantined.",exact=False)).to_be_visible()
            reg.get_by_role("button",name="Inspect package").click()
            reg.get_by_label("Native Skill title").fill("Package smoke skill")
            reg.get_by_label("Native Skill description").fill("Review supplied fixture context only.")
            button("Preview exact native Skill").click()
            expect(reg.get_by_text("Mapped advisory instructions",exact=True)).to_be_visible()
            button("Confirm advisory-only import").click()
            expect(reg.get_by_text("Pending Skill revision recorded.",exact=False)).to_be_visible()
            print("Raw ZIP quarantined, pending advisory native Skill imported",flush=True)
            reg.locator("select").filter(has=page.locator("option[value=package-smoke]")).select_option("package-smoke")
            reg.get_by_label("Exact revision").select_option(index=1)
            reg.get_by_label("Export format").select_option("agent_skills")
            reg.get_by_label("License",exact=True).fill("MIT")
            reg.get_by_label("Provenance",exact=True).fill("Synthetic browser fixture")
            with page.expect_download() as downloaded:
                button("Export reviewed content").click()
            blob=Path(downloaded.value.path()).read_bytes()
            with zipfile.ZipFile(io.BytesIO(blob)) as archive:
                assert MANIFEST["instructions"] in archive.read("package-smoke/SKILL.md").decode()
                assert all(not x.endswith("fixture.sh") for x in archive.namelist())
            print("Exact advisory archive exported without script member",flush=True)
            for width in (320,390,1366):
                page.set_viewport_size({"width":width,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),width
            page.evaluate("window.dispatchEvent(new Event('agentic_company:permissions-refresh'))")
            expect(reg.get_by_text("Reviewed releases",exact=True)).to_have_count(0)
            expect(reg.get_by_label("Skill archive")).to_have_count(0)
            assert not errors,errors
            print("Viewport bounds + permission refresh clearing passed",flush=True)
            browser.close()
