"""Private release catalog, exact selected install and reviewed Skill interchange."""
from hashlib import sha256
import io
from uuid import uuid4
import zipfile

from fastapi.testclient import TestClient
import pytest

from agentic_company.config_repository import request_digest
from agentic_company.main import create_app
from agentic_company.m6_native_registry import FullReleaseInstall, ReleaseInstall, _install_request_digest
from agentic_company.m6_skill_archive import SkillArchiveError, export_skill_archive
from test_config_runtime_activation import checked, published
from test_security import secured, signing_key, workspace, grant  # noqa: F401
from test_skills import MANIFEST, evaluate, propose


def test_install_selection_retains_unrelated_resources_and_pins_transitive_dependencies(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path}/registry.db")) as client:
        wid = checked(client.post("/api/workspaces", json={"name": "Registry", "blueprint_id": "blank"}))["id"]
        other = checked(client.post("/api/workspaces", json={"name": "Other", "blueprint_id": "blank"}))["id"]
        root = f"/api/workspaces/{wid}"
        repo, registry, skills = root + "/version-control", root + "/registry", root + "/skills"

        def post(path, **body):
            return checked(client.post(path, json={"request_id": str(uuid4()), **body}))

        post(repo + "/initialize")
        revisions = []
        for slug in ("incident-diagnosis", "change-impact", "unrelated-skill"):
            revision = checked(propose(client, skills, {**MANIFEST, "slug": slug}))
            checked(evaluate(client, skills, revision))
            revisions.append(revision)
        first, second, unrelated = revisions
        agent = checked(client.post(root + "/organization/agents", json={
            "name": "Researcher", "role": "Evidence reviewer", "skills": [first["slug"]]}))
        revision = checked(client.get(root + "/organization/agents/" + agent["id"] + "/revisions/1"))
        # The history API returns an immutable ref with the owning revision ID.
        agent_ref = {k: revision[k] for k in (
            "schema_version", "resource_kind", "workspace_id", "resource_id",
            "revision_id", "revision_number", "content_sha256")}
        post(repo + "/branches", name="install-here", source="main", expected_source_generation=1,
             expected_source_head=None)
        unrelated_ref = {"schema_version": 1, "resource_kind": "skill", "workspace_id": wid,
                         "resource_id": unrelated["slug"], "revision_id": unrelated["id"],
                         "revision_number": unrelated["version"], "content_sha256": unrelated["content_sha256"]}
        post(repo + "/branches/install-here/commits", entries=[unrelated_ref], expected_generation=1,
             expected_head=None, message="Retain unrelated branch configuration")
        release = published(client, repo, wid, "catalog", [first, second], [agent_ref])
        catalog_path = registry + "/releases/" + release["id"]
        catalog = checked(client.get(catalog_path))
        paths = {i["path"] for i in catalog["items"]}
        selected = f"agents/{agent['id']}.json"
        required = f"skills/{first['slug']}.json"
        assert paths == {selected, required, f"skills/{second['slug']}.json"}
        assert not catalog["execution_authority"] and not catalog["runtime_activated"]
        item = next(i for i in catalog["items"] if i["path"] == selected)
        assert item["dependency_paths"] == [required]
        assert item["ref"]["sha256"] == agent_ref["content_sha256"]
        assert item["visibility"] == "workspace_private"
        assert len(checked(client.get(catalog_path, params={"kind": "skill"}))["items"]) == 2
        assert client.get(catalog_path.replace(wid, other)).status_code == 404

        branch = registry + "/branches/install-here"
        params = {"release_id": release["id"], "resource_paths": [selected]}
        view = checked(client.get(branch + "/install-preview", params=params))
        assert view["resource_paths"] == [selected] and view["dependency_paths"] == [required]
        assert set(view["affected_paths"]) == {selected, required}
        assert view["installable"] and not view["runtime_activated"]
        whole = checked(client.get(branch + "/install-preview", params={"release_id": release["id"]}))
        assert view["preview_sha256"] != whole["preview_sha256"]
        assert client.get(branch + "/install-preview", params={**params, "resource_paths": [selected, selected]}).status_code == 422
        assert client.get(branch + "/install-preview", params={**params, "resource_paths": ["not-in-release"]}).status_code == 404
        payload = {"request_id": str(uuid4()), "release_id": release["id"], "confirm": True,
                   "expected_preview_sha256": view["preview_sha256"], "expected_generation": view["branch"]["generation"],
                   "expected_head": view["branch"]["head_commit_id"], "resource_paths": [selected]}
        assert client.post(branch + "/install", json={**payload, "resource_paths": [required]}).status_code == 409
        result = checked(client.post(branch + "/install", json=payload))
        assert not result["runtime_activated"]
        assert checked(client.post(branch + "/install", json=payload)) == result
        assert client.post(branch + "/install", json={**payload, "resource_paths": [required]}).status_code == 409
        assert client.post(branch + "/install", json={**payload, "request_id": str(uuid4())}).status_code == 409
        commit = checked(client.get(repo + "/commits/" + result["event"]["head_commit_id"]))
        assert {entry["path"] for entry in commit["tree"]["entries"]} == {
            selected, required, f"skills/{unrelated['slug']}.json"}
        assert all(not checked(client.get(f"{skills}/{r['slug']}/active"))["active"] for r in revisions)
        protected = registry + "/branches/main"
        protected_view = checked(client.get(protected + "/install-preview", params=params))
        assert not protected_view["installable"]
        assert client.post(protected + "/install", json={
            **payload, "request_id": str(uuid4()), "expected_generation": protected_view["branch"]["generation"],
            "expected_head": protected_view["branch"]["head_commit_id"],
            "expected_preview_sha256": protected_view["preview_sha256"]}).status_code == 403


def test_full_release_install_replay_digest_remains_compatible():
    wid, release, request = [str(uuid4()) for _ in range(3)]
    payload = FullReleaseInstall(request_id=request, release_id=release, expected_preview_sha256="a" * 64,
                                 expected_generation=1, expected_head=None, confirm=True)
    old = request_digest("registry-release-install", payload, workspace_id=wid, branch="topic")
    new = ReleaseInstall.model_validate(payload.model_dump())
    assert _install_request_digest(new, wid, "topic") == old
    assert _install_request_digest(new.model_copy(update={"resource_paths": ["skills/example.json"]}), wid, "topic") != old


def _agent_skill_zip(name, instructions):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(name + "/SKILL.md", "---\nname: " + name +
                         "\ndescription: Read only supplied test context.\nlicense: MIT\nallowed-tools: Bash\n---\n" + instructions)
        archive.writestr(name + "/scripts/fixture.sh", b"exit 88\n")
    return stream.getvalue()


@pytest.mark.parametrize("package_format", ["native", "agent_skills"])
def test_skill_import_requires_exact_package_and_independent_review(secured, package_format):
    client, _, token, _ = secured
    wid = workspace(client, token)
    other = workspace(client, token, "Unrelated")
    grant(client, token, wid, "reviewer", "reviewer")
    grant(client, token, wid, "viewer", "viewer")
    owner, reviewer, viewer = [{"Authorization": "Bearer " + token(who)} for who in ("admin", "reviewer", "viewer")]
    base = f"/api/workspaces/{wid}/registry/skill-packages"
    name, instructions = "review-package", MANIFEST["instructions"]
    if package_format == "native":
        raw = export_skill_archive(name=name, version="1", license="MIT", provenance="Disposable fixture",
                                   files={"SKILL.md": instructions.encode(), "scripts/fixture.sh": b"exit 88\n"})
    else:
        raw = _agent_skill_zip(name, instructions)
    digest = sha256(raw).hexdigest()
    params = {"request_id": str(uuid4()), "expected_sha256": digest, "package_format": package_format}
    headers = {**owner, "Content-Type": "application/zip"}
    assert client.post(base, params=params, headers=viewer, content=raw).status_code == 403
    assert client.post(base, params={**params, "expected_sha256": "a" * 64}, headers=headers, content=raw).status_code == 409
    package = checked(client.post(base, params=params, headers=headers, content=raw))
    assert checked(client.post(base, params=params, headers=headers, content=raw)) == package
    assert not package["execution_authority"]
    path = base + "/" + package["id"]
    details = checked(client.get(path, headers=reviewer))
    assert details["name"] == name and not details["execution_authority"]
    assert client.get(path.replace(wid, other), headers=owner).status_code == 404
    assert client.get(path, headers=viewer).status_code == 403
    assert client.get(path + "/download", headers=reviewer).content == raw
    mapping = {"archive_sha256": digest, "manifest_sha256": details["manifest_sha256"],
               "title": "Package Review", "description": "Review only the supplied bounded source."}
    preview = checked(client.post(path + "/preview", headers=reviewer, json=mapping))
    assert preview["native_manifest"]["instructions"] == instructions
    assert preview["native_manifest"]["mode"] == "advisory_prompt"
    assert preview["ignored_members"] == ["scripts/fixture.sh"]
    assert not preview["frontmatter_grants_authority"] and not preview["runtime_activated"]
    review = {**mapping, "request_id": str(uuid4()), "native_sha256": preview["native_sha256"],
              "expected_latest_version": 0, "confirm_reviewed_advisory_only": True}
    assert client.post(path + "/import", headers=owner, json=review).status_code == 403
    assert client.post(path + "/import", headers=reviewer, json={**review, "native_sha256": "b" * 64}).status_code == 409
    receipt = checked(client.post(path + "/import", headers=reviewer, json=review))
    assert receipt["initial_evaluation_state"] == "pending" and receipt["authority"] == "human_reviewer"
    assert checked(client.post(path + "/import", headers=reviewer, json=review)) == receipt
    active = checked(client.get(f"/api/workspaces/{wid}/skills/{name}/active", headers=reviewer))
    assert not active["active"]
    exported = client.post(base + "/export", headers=owner, json={
        "slug": name, "revision_id": receipt["revision_id"], "content_sha256": receipt["native_sha256"],
        "license": "MIT", "provenance": "Reviewed fixture", "confirm_selected_content": True,
        "package_format": package_format})
    assert exported.is_success, exported.text
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        assert all("scripts/" not in n for n in archive.namelist())


def test_native_archive_rejects_case_colliding_parent_paths():
    with pytest.raises(SkillArchiveError, match="Case-colliding"):
        export_skill_archive(name="review-package", version="1", license="MIT", provenance="Synthetic fixture",
                             files={"SKILL.md": MANIFEST["instructions"].encode(),
                                    "references/Folder/a.txt": b"a", "references/folder/b.txt": b"b"})
