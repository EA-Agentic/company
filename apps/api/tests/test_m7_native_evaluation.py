"""Native evaluation source, replay and review checks without provider calls."""
from uuid import uuid4

import pytest
from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_repository import digest
from agentic_company.m7_evaluation_engine import (
    ENGINE, LEGACY_ENGINE, MISSION_CHECKS, SuiteDefinition, canonical_definition,
    impact, selection,
)
from agentic_company.m7_evaluation_models import EvaluationSuiteRow
from test_resource_revision_acceptance import workspace_api  # noqa: F401
from test_security import secured, signing_key, workspace, grant  # noqa: F401


def ok(response):
    assert response.is_success, response.text
    return response.json()


def post(client, route, headers=None, **body):
    return client.post(route, json={"request_id": str(uuid4()), **body}, headers=headers)


def candidate(client, root, headers=None):
    repo = root + "/version-control"
    ok(post(client, repo + "/initialize", headers))
    ok(post(client, repo + "/branches", headers, name="candidate", source="main",
            expected_source_generation=1, expected_source_head=None))
    agent = ok(client.post(root + "/organization/agents", headers=headers,
                           json={"name": "Research specialist", "role": "Evidence reviewer"}))
    revision = ok(client.get(f"{root}/organization/agents/{agent['id']}/revisions/1", headers=headers))
    ref = {key: revision[key] for key in ("schema_version", "workspace_id", "resource_kind",
                                           "resource_id", "revision_id", "revision_number", "content_sha256")}
    ok(post(client, repo + "/branches/candidate/commits", headers,
            expected_generation=1, expected_head=None, entries=[ref],
            message="Add the reviewed research specialist"))
    preview = ok(client.get(repo + "/merge-preview", headers=headers,
                            params={"source": "candidate", "target": "main"}))
    change = ok(post(client, repo + "/changes", headers,
                     source="candidate", target="main",
                     expected_preview_sha256=preview["preview_sha256"],
                     reason="Review the exact research specialist"))
    return change


def suite(client, root, headers=None, **definition):
    return ok(post(client, root + "/evaluation/suites", headers, name="native-preview",
                   expected_latest_version=0, definition=definition))


def accept_suite(client, root, definition, headers=None):
    return post(client, root + f"/evaluation/suites/{definition['id']}/review", headers,
                definition_sha256=definition["definition_sha256"], decision="accepted",
                note="Inspected the exact deterministic test suite")


def binding(change):
    return {"expected_version": change["version"], "expected_preview_sha256": change["preview_sha256"],
            "expected_candidate_tree_sha256": change["candidate_tree_sha256"]}


def evaluation_body(change, definition):
    return {"request_id": str(uuid4()), **binding(change), "suite_id": definition["id"],
            "definition_sha256": definition["definition_sha256"], "change_id": change["id"],
            "confirm_isolated_preview": True}


def run_review(client, root, run, headers=None):
    return post(client, root + f"/evaluation/runs/{run['id']}/review", headers,
                receipt_sha256=run["receipt_sha256"], decision="accepted",
                note="Reviewed each exact candidate comparison")


def recheck(client, root, change, run, headers=None, **override):
    return client.post(root + f"/evaluation/runs/{run['id']}/recheck", headers=headers,
                       json={"receipt_sha256": run["receipt_sha256"], **binding(change),
                             "confirm_isolated_preview": True, **override})


def test_versioned_preview_recheck_and_reviewed_release(workspace_api):
    client, _, (root, other) = workspace_api
    change = candidate(client, root)
    definition = suite(client, root, mode="synthetic_shadow", cohort_percent=30,
                       optional_cases=["policy.explicit_deny", "policy.authorized_read"])
    assert definition["engine"] == ENGINE
    body = evaluation_body(change, definition)
    assert client.post(root + "/evaluation/runs", json=body).status_code == 409
    ok(accept_suite(client, root, definition))
    run = ok(client.post(root + "/evaluation/runs", json=body))
    assert run["receipt"]["engine"] == ENGINE
    comp = run["receipt"]["comparison"]
    required = set(comp["selection"]["required"])
    assert set(MISSION_CHECKS) <= required
    assert "resource.agent" in required
    assert comp["gate_passed"] and not run["current_evaluation_ready"]
    for side in comp["results"].values():
        assert side["provider_calls"] == side["external_effects"] == 0
        assert all(case["state"] == "passed" for case in side["cases"])
    assert ok(client.post(root + "/evaluation/runs", json=body))["receipt_sha256"] == run["receipt_sha256"]
    assert client.post(root + "/evaluation/runs", json={**body, "request_id": str(uuid4())}).status_code == 409
    assert recheck(client, other, change, run).status_code == 404
    assert recheck(client, root, change, run, receipt_sha256="0" * 64).status_code == 409
    checked = ok(recheck(client, root, change, run))
    assert checked["matches_recorded"] and not checked["recorded_review_changed"]
    assert not checked["runtime_activated"]
    assert len(ok(client.get(root + "/evaluation/runs"))["items"]) == 1
    repo = root + "/version-control"
    path = repo + "/changes/" + change["id"]
    ok(post(client, path + "/review", **binding(change), decision="accepted",
            note="Reviewed the independent configuration candidate"))
    approved = ok(client.get(path))
    assert post(client, path + "/merge", **binding(approved), confirm=True).status_code == 409
    ok(run_review(client, root, run))
    assert ok(client.get(root + "/evaluation/changes/" + change["id"]))["evaluation"]["current_evaluation_ready"]
    merged = ok(post(client, path + "/merge", **binding(approved), confirm=True))
    commit = ok(client.get(repo + "/commits/" + merged["head_commit_id"]))
    release = ok(post(client, repo + "/releases", tag="evaluated-release", change_id=change["id"],
                      commit_id=commit["id"], expected_commit_sha256=commit["commit_sha256"]))
    assert digest(release["manifest"]["tree"]) == change["candidate_tree_sha256"]
    merged_change = ok(client.get(path))
    assert ok(recheck(client, root, merged_change, run))["matches_recorded"]
    ok(post(client, root + f"/evaluation/suites/{definition['id']}/stop",
            definition_sha256=definition["definition_sha256"], reason="Stop this reviewed configuration profile",
            confirm=True))
    assert recheck(client, root, merged_change, run).status_code == 409
    assert not ok(client.get(root + "/evaluation/changes/" + change["id"]))["evaluation"]["current_evaluation_ready"]
    assert post(client, repo + "/channels/sandbox", release_id=release["id"],
                expected_generation=0, manifest_sha256=release["manifest_sha256"]).status_code == 409


def test_required_external_remains_blocked_and_cannot_be_reviewed(workspace_api):
    client, _, (root, _) = workspace_api
    change = candidate(client, root)
    definition = suite(client, root, required_external=["live_model_quality", "functional_qa"])
    ok(accept_suite(client, root, definition))
    run = ok(client.post(root + "/evaluation/runs", json=evaluation_body(change, definition)))
    comp = run["receipt"]["comparison"]
    assert comp["required_blockers"] == ["functional_qa", "live_model_quality"]
    assert comp["gate_passed"] is False
    assert ok(recheck(client, root, change, run))["comparison"]["gate_passed"] is False
    assert run_review(client, root, run).status_code == 409
    path = root + "/version-control/changes/" + change["id"]
    ok(post(client, path + "/review", **binding(change), decision="accepted",
            note="Reviewed only the configuration candidate"))
    assert post(client, path + "/merge", **binding(ok(client.get(path))), confirm=True).status_code == 409


@pytest.mark.parametrize("generation", [LEGACY_ENGINE, "native-config-evaluation/v2"])
def test_historical_suite_remains_readable(workspace_api, generation):
    client, factory, (root, _) = workspace_api
    wid = root.rsplit("/", 1)[1]
    definition = canonical_definition(SuiteDefinition(max_checks=24), generation)
    sid = str(uuid4())
    with factory.begin() as session:
        session.add(EvaluationSuiteRow(id=sid, workspace_id=wid, name="legacy-preview",
                    version=1, author="local-operator", request_id=str(uuid4()),
                    definition_json=canonical_json(definition).decode(), definition_sha256=digest(definition)))
    previous = next(item for item in ok(client.get(root + "/evaluation/suites"))["items"] if item["id"] == sid)
    assert previous["engine"] == generation
    assert previous["definition_sha256"] == digest(definition)
    ok(accept_suite(client, root, previous))
    change = candidate(client, root)
    run = ok(client.post(root + "/evaluation/runs", json=evaluation_body(change, previous)))
    assert run["receipt"]["engine"] == generation
    assert bool(set(MISSION_CHECKS) & set(run["receipt"]["comparison"]["selection"]["cases"])) == (generation != LEGACY_ENGINE)
    assert not {"model_contract", "mcp_catalog"}.intersection(definition["resource_checks"])
    assert ok(recheck(client, root, change, run))["matches_recorded"]
    ok(run_review(client, root, run))


def test_recheck_refuses_current_role_revocation_and_independent_review(secured):
    client, _, token, _ = secured
    wid = workspace(client, token)
    root = f"/api/workspaces/{wid}"
    reviewer = grant(client, token, wid, "reviewer", "reviewer")
    editor = grant(client, token, wid, "editor", "editor")
    auth = lambda subject: {"Authorization": "Bearer " + token(subject)}
    admin, review, edit = [auth(subject) for subject in ("admin", "reviewer", "editor")]
    definition = suite(client, root, admin)
    assert accept_suite(client, root, definition, admin).status_code == 403
    ok(accept_suite(client, root, definition, review))
    change = candidate(client, root, admin)
    run = ok(client.post(root + "/evaluation/runs", headers=edit, json=evaluation_body(change, definition)))
    assert run_review(client, root, run, admin).status_code == 403
    assert run_review(client, root, run, edit).status_code == 403
    ok(run_review(client, root, run, review))
    assert ok(recheck(client, root, change, run, edit))["matches_recorded"]
    assert client.delete(root + f"/members/{reviewer}", headers=admin).is_success
    assert recheck(client, root, change, run, edit).status_code == 409
    assert client.delete(root + f"/members/{editor}", headers=admin).is_success
    assert recheck(client, root, change, run, edit).status_code == 403


def test_impact_follows_dependency_edges_and_v2_covers_new_native_resources():
    def ref(kind, rid, version=1):
        return {"workspace_id": "workspace", "resource_kind": kind, "resource_id": rid,
                "revision_number": version}
    agent, skill, note = ref("agent", "a"), ref("skill", "b"), ref("memory_note", "c")
    def tree(selected_skill, selected_note):
        return {"workspace_id": "workspace", "entries": [
                {"path": "agents/a.json", "revision": agent},
                {"path": "skills/b.json", "revision": selected_skill},
                {"path": "memory/c.json", "revision": selected_note}],
                "dependency_lock": [{"agent_id": "a", "skill_revision": selected_skill}]}
    left = tree(skill, note)
    right = tree(ref("skill", "b", 2), ref("memory_note", "c", 2))
    changes = impact(left, right)
    assert changes["affected_paths"] == ["agents/a.json", "memory/c.json", "skills/b.json"]
    plan = selection(SuiteDefinition(), "a"*64, changes, ENGINE)
    assert {"resource.agent", "resource.skill", "resource.memory_note"} <= set(plan["required"])
    with pytest.raises(ValueError, match="Unsupported affected resource"):
        selection(SuiteDefinition(), "a"*64, changes, LEGACY_ENGINE)


def test_current_case_drift_cannot_be_reviewed(workspace_api, monkeypatch):
    from agentic_company import m7_evaluation_engine as engine
    client, _, (root, _) = workspace_api
    change = candidate(client, root)
    definition = suite(client, root)
    ok(accept_suite(client, root, definition))
    run = ok(client.post(root + "/evaluation/runs", json=evaluation_body(change, definition)))
    policy_case = engine._policy_case

    def regressed(case):
        if case == "policy.cross_scope":
            return False, {"actual_allowed": True, "expected_allowed": False, "reason": "synthetic regression"}
        return policy_case(case)

    monkeypatch.setattr(engine, "_policy_case", regressed)
    result = ok(recheck(client, root, change, run))
    assert not result["matches_recorded"]
    assert not result["comparison"]["gate_passed"]
    assert "policy.cross_scope" in result["comparison"]["required_blockers"]
    assert run_review(client, root, run).status_code == 409
    # The original immutable observation remains inspectable and unchanged.
    assert ok(client.get(root + "/evaluation/changes/" + change["id"]))["evaluation"]["receipt_sha256"] == run["receipt_sha256"]
