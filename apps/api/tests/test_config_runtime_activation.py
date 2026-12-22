"""Reviewed release activation and rollback through the native API and Skill reader."""
from uuid import uuid4

import pytest
from sqlalchemy import event, text
from agentic_company.chat_dispatch import dispatch_reserved_chat_run
from agentic_company.config_repository import digest
from agentic_company.oidc import SecuritySettings
from agentic_company.db import SkillActivationEventRow

from agentic_company.runtime_prompt_skills import prompt_skills_for_agent
from test_model_connections import master_key  # noqa: F401
from test_chat_execution_path import start_body
from test_run_capabilities import bundle  # noqa: F401
from test_security import grant, secured, signing_key, workspace  # noqa: F401
from test_skills import MANIFEST, activate, evaluate, propose
from test_task_native_execution import native_task  # noqa: F401
from test_workspace_invitations import parallel


def checked(response):
    assert response.is_success, response.text
    return response.json()


def published(client, root, wid, tag, revisions, other_refs=()):
    def post(path, **body):
        return checked(client.post(root + path, json={"request_id": str(uuid4()), **body}))

    main = next(b for b in checked(client.get(root + "/branches"))["items"] if b["name"] == "main")
    post("/branches", name=tag, source="main", expected_source_generation=main["generation"],
         expected_source_head=main["head_commit_id"])
    refs = [{"schema_version": 1, "resource_kind": "skill", "workspace_id": wid,
             "resource_id": r["slug"], "revision_id": r["id"], "revision_number": r["version"],
             "content_sha256": r["content_sha256"]} for r in revisions]
    post(f"/branches/{tag}/commits", entries=[*refs, *other_refs], expected_generation=1,
         expected_head=main["head_commit_id"], message="Record reviewed workspace Skill revisions")
    preview = checked(client.get(root + "/merge-preview", params={"source": tag, "target": "main"}))
    change = post("/changes", source=tag, target="main", expected_preview_sha256=preview["preview_sha256"],
                  reason="Review the exact workspace configuration revisions")
    path = "/changes/" + change["id"]
    binding = {"expected_preview_sha256": change["preview_sha256"],
               "expected_candidate_tree_sha256": change["candidate_tree_sha256"]}
    post(path + "/review", expected_version=1, decision="accepted", note="Checked the Skill revisions", **binding)
    merged = post(path + "/merge", expected_version=2, confirm=True, **binding)
    commit = checked(client.get(root + "/commits/" + merged["head_commit_id"]))
    return post("/releases", tag=tag, change_id=change["id"], commit_id=commit["id"],
                expected_commit_sha256=commit["commit_sha256"])


def test_protected_runtime_activation_and_rollback(bundle, monkeypatch):
    client, wid = bundle["client"], bundle["wid"]
    root = f"/api/workspaces/{wid}"
    skills, repo = root + "/skills", root + "/version-control"
    checked(client.post(repo + "/initialize", json={"request_id": str(uuid4())}))
    old, new = [], []
    for slug in ("incident-diagnosis", "change-impact"):
        definition = {**MANIFEST, "slug": slug, "scope": "conversation"}
        first = checked(propose(client, skills, definition))
        checked(evaluate(client, skills, first))
        checked(activate(client, skills, first))
        second = checked(propose(client, skills, {**definition, "instructions": definition["instructions"] +
                                                   " Explain each change in context."}, version=1))
        checked(evaluate(client, skills, second))
        old.append(first)
        new.append(second)
    agent = checked(client.put(root + "/organization/agents/" + bundle["agent"], json={
        "expected_version": 1, "role": "Writer", "skills": [r["slug"] for r in old]}))

    def observed():
        with bundle["factory"]() as session:
            selected = prompt_skills_for_agent(session, wid, agent["id"], "conversation")
            return {r.id for r, _, _ in selected.revisions}

    first, second = [published(client, repo, wid, tag, revs) for tag, revs in
                     (("baseline", old), ("replacement", new))]
    def preview(release):
        path = repo + "/releases/" + release["id"]
        result = checked(client.get(path + "/activation-preview"))
        return path + "/activate", {"expected_preview_sha256": result["preview_sha256"],
                                   "request_id": str(uuid4()), "confirm_workspace_activation": True}

    assert observed() == {r["id"] for r in old}
    assert client.get(repo + "/releases/" + first["id"] + "/activation-preview").status_code == 409
    monkeypatch.setenv("AGENTIC_COMPANY_RUNTIME_ACTIVATION_WORKSPACE", wid)
    baseline, payload = preview(first)
    checked(client.post(baseline, json=payload))
    target, payload = preview(second)
    def fail_receipt(mapper, connection, row):
        raise RuntimeError("Injected activation receipt failure")

    event.listen(SkillActivationEventRow, "before_insert", fail_receipt)
    try:
        with pytest.raises(RuntimeError, match="Injected activation receipt failure"):
            client.post(target, json=payload)
    finally:
        event.remove(SkillActivationEventRow, "before_insert", fail_receipt)
    assert observed() == {r["id"] for r in old}
    assert checked(client.get(target.removesuffix("/activate") + "/activation-preview"))["preview"]["generation"] == 1
    race = parallel(lambda: client.post(target, json=payload),
                    lambda: client.post(target, json={**payload, "request_id": str(uuid4())}))
    assert sorted(r.status_code for r in race) == [201, 409]
    winner = next(r for r in race if r.is_success)
    receipt = checked(winner)
    replay = {**payload, "request_id": receipt["request_id"]}
    assert checked(client.post(target, json=replay)) == receipt
    assert receipt["generation"] == 2
    assert client.post(baseline, json=replay).status_code == 409
    assert observed() == {r["id"] for r in new}
    quote = checked(client.get(bundle["readiness"]))
    checked(client.post(bundle["path"] + "/start", json=start_body(quote)))
    pin = checked(client.get(bundle["path"] + "/run"))["configuration_pin"]
    activation = pin["identity"]["runtime_skill_activation"]
    assert pin["identity"]["schema_version"] == 2 and activation["generation"] == 2
    assert activation["release_id"] == second["id"] and set(activation["skills"]) == {r["slug"] for r in new}
    restore, rollback = preview(first)
    result = checked(client.post(restore, json=rollback))
    assert result["generation"] == 3 and observed() == {r["id"] for r in old}
    assert checked(client.get(bundle["path"] + "/run"))["configuration_pin"] == pin
    trace = checked(client.get(bundle["path"] + "/run/trace"))
    assert trace["configuration"]["admission_sha256"] == pin["sha256"]
    assert trace["configuration"]["activation"]["release_id"] == second["id"]
    assert trace["configuration"]["activation"]["generation"] == 2
    assert "skills" not in trace["configuration"]["activation"]
    target, stale = preview(second)
    checked(client.post(skills + "/incident-diagnosis/deactivate", json={"expected_generation": 3, "confirm": True}))
    assert client.post(target, json=stale).status_code == 409
    assert checked(client.get(skills + "/change-impact/active"))["revision_id"] == old[1]["id"]
    assert checked(client.get(skills + "/incident-diagnosis/active"))["active"] is False
    with bundle["factory"]() as session:
        if session.get_bind().dialect.name == "postgresql":
            for role, expected in (("agentic_company_api", (True, True, False, False)),
                                   ("agentic_company_model_worker", (False, False, False, False))):
                assert tuple(session.scalar(text("select has_table_privilege(:role, 'workspace_config_activations', :priv)"),
                                            {"role": role, "priv": permission})
                             for permission in ("SELECT", "INSERT", "UPDATE", "DELETE")) == expected



def test_runtime_activation_requires_current_workspace_admin(secured):
    client, _, token, _ = secured
    wid = workspace(client, token)
    grant(client, token, wid, "editor", "editor")
    headers = {"Authorization": "Bearer " + token("editor")}
    base = f"/api/workspaces/{wid}/version-control/releases/{uuid4()}"
    assert client.get(base + "/activation-preview", headers=headers).status_code == 403
    assert client.post(base + "/activate", json={}, headers=headers).status_code == 403


def test_reviewed_validation_selection_binds_exact_native_task(native_task):
    client, _, worker, wid, task_url, task, _, _ = native_task
    root = f"/api/workspaces/{wid}"
    repo = root + "/version-control"
    checked(client.post(repo + "/initialize", json={"request_id": str(uuid4())}))
    agent = task["owner_agent_id"]
    skills = root + "/skills"
    skill = checked(propose(client, skills, {**MANIFEST, "scope": "conversation"}))
    checked(evaluate(client, skills, skill))
    checked(activate(client, skills, skill))
    agent_path = f"{root}/organization/agents/{agent}"
    entry = checked(client.put(agent_path, json={"expected_version": 1, "role": "Tester", "skills": [skill["slug"]]}))
    revision = checked(client.get(f"{agent_path}/revisions/{entry['version']}"))
    keys = ("schema_version", "resource_kind", "workspace_id", "resource_id", "revision_id", "revision_number",
            "content_sha256")
    release = published(client, repo, wid, "agent-baseline", [skill], [{k: revision[k] for k in keys}])
    selected = checked(client.post(repo + "/channels/sandbox", json={
        "request_id": str(uuid4()), "release_id": release["id"], "expected_generation": 0,
        "manifest_sha256": release["manifest_sha256"]}))
    assert selected["runtime_activated"] is False
    path = task_url + "/native-run"
    selection = {"channel": "sandbox", "expected_generation": 1, "release_id": release["id"],
                 "manifest_sha256": release["manifest_sha256"]}
    request = {"expected_task_version": task["version"], "output_tokens": 128, "release_selection": selection}
    for stale in ({"expected_generation": 2}, {"manifest_sha256": "0"*64}, {"channel": "staging"}):
        assert client.post(path + "/quote", json={**request, "release_selection": {**selection, **stale}}).status_code == 409
    quote = checked(client.post(path + "/quote", json=request))
    body = {**request, "request_id": str(uuid4()), "expected_quote_sha256": quote["quote_sha256"],
            "confirm_reservation_amount": quote["reservation_amount"], "budget_unit": quote["budget_unit"],
            "confirm_provider_send": True}
    result = checked(client.post(path, json=body))
    assert checked(client.post(path, json=body)) == result
    assert quote["configuration_release"]["agent_revision"]["revision_id"] == revision["revision_id"]
    observed = checked(client.get(path))
    assert observed["configuration_release"] == quote["configuration_release"]
    assert observed["configuration_release"]["skill_dependency_sha256"] == digest(
        [item["skill_revision"] for item in release["manifest"]["tree"]["dependency_lock"]])
    inspection = f"{root}/conversations/{result['conversation_id']}/turns/{result['turn_id']}/run"
    first = checked(client.get(inspection))["configuration_pin"]
    assert first["identity"]["skills"][0]["revision_id"] == skill["id"]
    checked(client.put(agent_path, json={"expected_version": entry["version"], "role": "Tester", "enabled": False}))

    def prohibited(*args, **kwargs):
        pytest.fail("Provider dispatch followed revoked Agent authority")

    dispatch_reserved_chat_run(worker, SecuritySettings(), wid, result["run_id"], send=prohibited)
    after = checked(client.get(inspection))
    assert after["configuration_pin"] == first and after["model_calls"] == [] and after["state"] == "cancelled"
    assert checked(client.get(path))["configuration_release"] == observed["configuration_release"]
