"""Organization contract tests: independent roles, teams, graph edges and handoffs."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentic_company.main import create_app


@pytest.fixture
def organization_app(tmp_path):
    # Lifespan workers and HTTP handlers need independent connections.
    # An in-memory StaticPool shares a single transaction across threads.
    return create_app(f"sqlite:///{tmp_path / 'organization.db'}")


def workspace(client, name="Company"):
    return client.post("/api/workspaces", json={"name": name, "blueprint_id": "autonomous-company"}).json()["id"]


def org(wid):
    return f"/api/workspaces/{wid}/organization"


def create_agents(client, base, names):
    result = {}
    for name in names:
        response = client.post(base + "/agents", json={
            "name": name if len(name) >= 2 else "Agent " + name, "role": name if len(name) >= 2 else "Agent " + name, "capabilities": ["research"], "skills": ["doc-search"]
        })
        assert response.status_code == 201
        result[name] = response.json()["id"]
    return result


def request(key, ids, sender, recipient, *, kind="consult", mission=None, parent=None):
    return {
        "request_key": key, "mission_id": mission, "parent_id": parent,
        "from_agent_id": ids[sender], "to_agent_id": ids[recipient],
        "kind": kind, "purpose": "Diagnose a broken integration safely",
        "expected_result": "A technical explanation with evidence",
    }


def test_builtin_templates_are_real_data_and_install_in_one_workspace(organization_app):
    with TestClient(organization_app) as client:
        wid = workspace(client)
        base = org(wid)
        templates = client.get(base + "/templates").json()
        assert {"company", "team", "project", "mission", "custom"}.issubset(
            {t["id"] for t in templates}
        )
        apply = base + "/templates/company/apply"
        preview = client.post(apply, json={"dry_run": True})
        assert preview.status_code == 200, preview.text
        plan = preview.json()
        assert plan["version"] == 1 and plan["conflicts"] == []
        assert len(plan["agents"]) == 5 and len(plan["relations"]) == 6
        assert client.get(base + "/agents").json() == []
        assert client.get(base + "/teams").json() == []
        expected = {"expected_plan_sha256": plan["plan_sha256"]}
        assert client.post(apply, json={**expected, "team_name": "Different Team"}).status_code == 409
        applied = client.post(apply, json=expected)
        assert applied.status_code == 201
        entry = applied.json()
        assert len(entry["agent_ids"]) == 5
        assert len(client.get(base + "/agents").json()) == 5
        teams = client.get(base + "/teams").json()
        assert len(teams) == 1 and len(teams[0]["member_ids"]) == 5
        assert len(client.get(base + "/relations").json()) >= 5
        assert client.post(apply, json={"dry_run": True}).json()["conflicts"]
        assert client.post(apply, json=expected).status_code == 409
        second = workspace(client, "Another Company")
        assert client.get(org(second) + "/agents").json() == []
        assert client.post(org(second) + "/templates/company/apply", json=expected).status_code == 409
        assert client.post(org(second) + "/templates/company/apply", json={}).status_code == 201


def test_preview_reports_conflicts_before_writing_any_team_or_agent(organization_app):
    with TestClient(organization_app) as client:
        base = org(workspace(client))
        saved = client.post(base + "/templates", json={"definition": {
            "name": "Duplicate roles", "team_name": "Review Team",
            "roles": [{"key": "dev-one", "title": "Developer"}, {"key": "dev-two", "title": "Developer"}],
            "edges": [{"source": "dev-one", "target": "dev-two", "kind": "reports_to"},
                      {"source": "dev-two", "target": "dev-one", "kind": "reports_to"}],
        }})
        assert saved.status_code == 201, saved.text
        apply = base + f"/templates/{saved.json()['id']}/apply"
        response = client.post(apply, json={"dry_run": True})
        assert response.status_code == 200
        assert response.json()["conflicts"] == ["Template generates duplicate Agent names", "Reporting hierarchy cycle"]
        assert client.post(apply, json={}).status_code == 409
        assert client.get(base + "/agents").json() == []
        assert client.get(base + "/teams").json() == []
        assert client.get(base + "/relations").json() == []


@pytest.mark.skipif(not os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL"), reason="Disposable API role URL is required")
def test_concurrent_template_confirmation_creates_one_team(monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with TestClient(create_app(os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])) as client:
        base = org(workspace(client))
        apply = base + "/templates/company/apply"
        plan = client.post(apply, json={"dry_run": True}).json()
        confirmed = {"expected_plan_sha256": plan["plan_sha256"]}
        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(lambda _: client.post(apply, json=confirmed), range(2)))
        assert sorted(response.status_code for response in responses) == [201, 409]
        assert len(client.get(base + "/teams").json()) == 1
        assert len(client.get(base + "/agents").json()) == 5


def test_reporting_cycle_and_single_manager_guards_and_editable_relations(organization_app):
    with TestClient(organization_app) as client:
        wid = workspace(client)
        base = org(wid)
        ids = create_agents(client, base, ["Director", "Manager", "Developer"])
        link = {"source_id": ids["Developer"], "target_id": ids["Manager"], "kind": "reports_to"}
        a = client.post(base + "/relations", json=link)
        assert a.status_code == 201
        assert client.post(base + "/relations", json=link).json()["id"] == a.json()["id"]
        assert client.post(base + "/relations", json={
            "source_id": ids["Developer"], "target_id": ids["Director"], "kind": "reports_to"
        }).status_code == 409
        assert client.post(base + "/relations", json={
            "source_id": ids["Manager"], "target_id": ids["Developer"], "kind": "reports_to"
        }).status_code == 409
        assert client.post(base + "/relations", json={
            "source_id": ids["Director"], "target_id": ids["Manager"], "kind": "reports_to"
        }).status_code == 201
        assert client.delete(base + "/relations/" + a.json()["id"]).status_code == 204
        assert client.post(base + "/relations", json={
            "source_id": ids["Developer"], "target_id": ids["Director"], "kind": "reports_to"
        }).status_code == 201


def test_agent_profile_versioning_and_team_membership_updates(organization_app):
    with TestClient(organization_app) as client:
        wid = workspace(client)
        base = org(wid)
        aid = create_agents(client, base, ["Researcher"])["Researcher"]
        first = client.get(base + "/agents").json()[0]
        assert first["version"] == 1
        payload = {
            "expected_version": 1, "role": "Senior Researcher",
            "capabilities": ["research", "debugging"], "skills": ["docs"],
            "enabled": True,
        }
        updated = client.put(base + "/agents/" + aid, json=payload)
        assert updated.status_code == 200 and updated.json()["version"] == 2
        assert client.put(base + "/agents/" + aid, json=payload).status_code == 409
        team = client.post(base + "/teams", json={"name": "Platform Team"}).json()
        member_url = base + "/teams/" + team["id"] + "/members"
        assert client.post(member_url, json={"agent_id": aid}).status_code == 201
        assert client.post(member_url, json={"agent_id": aid}).json()["already_member"] is True
        assert client.put(base + "/teams/" + team["id"], json={"name": "AgentOps Team"}).status_code == 200
        assert client.delete(member_url + "/" + aid).status_code == 204
        assert client.get(base + "/teams").json()[0]["member_ids"] == []


def test_disabling_agent_preserves_existing_membership_reporting_and_accountable_owner(organization_app):
    with TestClient(organization_app) as client:
        wid = workspace(client)
        base = org(wid)
        ids = create_agents(client, base, ['Researcher', 'Reviewer'])
        team = client.post(base + '/teams', json={'name': 'Research team'}).json()
        assert client.post(base + f"/teams/{team['id']}/members", json={'agent_id': ids['Researcher']}).status_code == 201
        relation = client.post(base + '/relations', json={
            'source_id': ids['Researcher'], 'target_id': ids['Reviewer'], 'kind': 'reports_to'}).json()
        mid = client.post(f'/api/workspaces/{wid}/missions', json={
            'objective': 'Review a bounded source with an accountable owner'}).json()['id']
        owner = f'/api/workspaces/{wid}/missions/{mid}/owner'
        assert client.post(owner, json={'agent_id': ids['Researcher']}).status_code == 200
        assert client.put(base + '/agents/' + ids['Researcher'], json={
            'expected_version': 1, 'role': 'Researcher', 'capabilities': ['research'],
            'skills': ['doc-search'], 'enabled': False}).status_code == 200
        assert client.get(base + '/teams').json()[0]['member_ids'] == [ids['Researcher']]
        assert client.get(base + '/relations').json()[0]['id'] == relation['id']
        assert client.get(owner).json()['agent_id'] == ids['Researcher']
        assert client.get(base + '/collaborations').json() == []
        # Preserved organization links must not authorize new disabled-Agent work.
        assert client.post(base + '/collaborations', json=request(
            'disabled-consult', ids, 'Researcher', 'Reviewer', mission=mid)).status_code == 409


def test_mission_owner_consultation_does_not_transfer_but_handoff_does(tmp_path):
    url = "sqlite:///" + str(tmp_path / "org.db")
    with TestClient(create_app(url)) as client:
        wid = workspace(client)
        base = org(wid)
        ids = create_agents(client, base, ["Developer", "Researcher", "QA"])
        mission = client.post(f"/api/workspaces/{wid}/missions", json={
            "objective": "Fix checkout regressions and verify the artifact"
        }).json()["id"]
        owner_url = f"/api/workspaces/{wid}/missions/{mission}/owner"
        assert client.post(owner_url, json={"agent_id": ids["Developer"]}).status_code == 200
        first = request("consult-1001", ids, "Developer", "Researcher", mission=mission)
        consult = client.post(base + "/collaborations", json=first)
        assert consult.status_code == 201
        consult_id = consult.json()["id"]
        assert client.post(base + "/collaborations", json=first).json()["id"] == consult_id
        assert client.post(base + "/collaborations", json={**first, "purpose": "Different question"}).status_code == 409
        assert client.post(base + f"/collaborations/{consult_id}/respond", json={
            "actor_agent_id": ids["Developer"], "accepted": True,
            "result": "Incorrect actor cannot reply here"
        }).status_code == 403
        assert client.post(base + f"/collaborations/{consult_id}/respond", json={
            "actor_agent_id": ids["Researcher"], "accepted": True,
            "result": "Manual takeover should not bypass the advisory worker"
        }).status_code == 409
        from agentic_company.db import make_session_factory
        from agentic_company.collaboration_worker import process_one
        engine, factory = make_session_factory(url)
        try:
            assert process_one(factory, url, adviser=lambda _id, _context: {
                "answer": "Check the plugin hook registration and compare expected return values.",
                "uncertainty": "No repository tools were available.",
            })
        finally:
            engine.dispose()
        response = client.get(base + "/collaborations").json()
        assert response[0]["state"] == "answered"
        assert client.get(owner_url).json()["agent_id"] == ids["Developer"]
        handoff = client.post(base + "/collaborations", json=request(
            "handoff-1001", ids, "Developer", "QA", kind="handoff", mission=mission
        ))
        assert handoff.status_code == 201
        assert client.get(owner_url).json()["agent_id"] == ids["Developer"]
        accepted = client.post(base + f"/collaborations/{handoff.json()['id']}/respond", json={
            "actor_agent_id": ids["QA"], "accepted": True,
            "result": "Accepting responsibility for verification"
        })
        assert accepted.status_code == 200
        assert client.get(owner_url).json()["agent_id"] == ids["QA"]
        assert client.post(owner_url, json={"agent_id": ids["Developer"]}).status_code == 409
        assert client.post(base + "/collaborations", json=request(
            "handoff-1002", ids, "Developer", "Researcher", kind="handoff", mission=mission
        )).status_code == 409


def test_nested_consults_enforce_hop_budget_and_no_cycles(organization_app):
    with TestClient(organization_app) as client:
        wid = workspace(client)
        base = org(wid)
        ids = create_agents(client, base, ["A", "B", "C", "D", "E"])
        first = client.post(base + "/collaborations", json=request("query-0001", ids, "A", "B")).json()
        second = client.post(base + "/collaborations", json=request(
            "query-0002", ids, "B", "C", parent=first["id"]
        ))
        assert second.status_code == 201
        assert client.post(base + "/collaborations", json=request(
            "query-0003", ids, "C", "A", parent=second.json()["id"]
        )).status_code == 409
        third = client.post(base + "/collaborations", json=request(
            "query-0004", ids, "C", "D", parent=second.json()["id"]
        ))
        assert third.status_code == 201
        assert third.json()["hops"] == 3
        assert client.post(base + "/collaborations", json=request(
            "query-0005", ids, "D", "E", parent=third.json()["id"]
        )).status_code == 409


def test_escalation_needs_configured_manager_and_scope(organization_app):
    with TestClient(organization_app) as client:
        wid = workspace(client)
        other = workspace(client, "Foreign Workspace")
        base = org(wid)
        ids = create_agents(client, base, ["Developer", "Manager"])
        foreign = create_agents(client, org(other), ["Other"])["Other"]
        assert client.post(base + "/relations", json={
            "source_id": ids["Developer"], "target_id": foreign, "kind": "reports_to"
        }).status_code == 404
        escalation = request("escalate-001", ids, "Developer", "Manager", kind="escalate")
        assert client.post(base + "/collaborations", json=escalation).status_code == 409
        assert client.post(base + "/relations", json={
            "source_id": ids["Developer"], "target_id": ids["Manager"], "kind": "reports_to"
        }).status_code == 201
        assert client.post(base + "/collaborations", json=escalation).status_code == 201
        assert client.get(org(other) + "/collaborations").json() == []


def test_custom_templates_can_evolve_without_mutating_old_versions(organization_app):
    with TestClient(organization_app) as client:
        wid = workspace(client)
        base = org(wid)
        template = {
            "name": "Support Pod", "team_name": "Support",
            "roles": [
                {"key": "lead", "title": "Support Lead", "capabilities": ["support"]},
                {"key": "specialist", "title": "Support Specialist", "capabilities": ["diagnostics"]},
            ],
            "edges": [{"source": "specialist", "target": "lead", "kind": "reports_to"}],
        }
        created = client.post(base + "/templates", json={"definition": template})
        assert created.status_code == 201
        tid = created.json()["id"]
        revision = client.post(base + f"/templates/{tid}/revise", json={
            "expected_version": 1, "definition": {**template, "team_name": "Tier 2"}
        })
        assert revision.status_code == 201
        assert revision.json()["version"] == 2
        assert client.post(base + f"/templates/{tid}/revise", json={
            "expected_version": 1, "definition": template
        }).status_code == 409
        first = client.post(base + f"/templates/{tid}/apply", json={})
        assert first.status_code == 201 and first.json()["team_name"] == "Support"
        current = base + f"/templates/{revision.json()['id']}/apply"
        preview = client.post(current, json={"dry_run": True}).json()
        assert preview["version"] == 2
        second = client.post(current, json={"expected_plan_sha256": preview["plan_sha256"]})
        assert second.status_code == 201 and second.json()["team_name"] == "Tier 2"
        assert second.json()["version"] == 2
        assert len(client.get(base + "/agents").json()) == 4


def portable_template(definition):
    return {"format": "agentic_company.organization-template.v1", "definition": definition}


def example_blueprint():
    path = Path(__file__).resolve().parents[1] / "examples" / "review-team.blueprint.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_blueprint_example_preserves_authority_and_reviews_each_revision(organization_app):
    extension = example_blueprint()
    with TestClient(organization_app) as client:
        base = org(workspace(client))
        other = org(workspace(client, "Other workspace"))
        path = base + "/templates"
        assert extension["portable"]["manifest"]["core"] == client.get("/openapi.json").json()["info"]["version"]

        preview = client.post(path, json=extension)
        assert preview.status_code == 200, preview.text
        assert preview.json()["manifest"] == extension["portable"]["manifest"]
        assert all(row["builtin"] for row in client.get(path).json())
        confirm = {**extension, "expected_plan_sha256": preview.json()["plan_sha256"]}
        assert client.post(other + "/templates", json=confirm).status_code == 409

        changed = deepcopy(confirm)
        changed["portable"]["manifest"]["version"] = "1.1.0"
        assert client.post(path, json=changed).status_code == 409
        imported = client.post(path, json=confirm)
        assert imported.status_code == 201, imported.text
        assert client.get(base + "/teams").json() == []
        assert client.get(base + "/agents").json() == []
        assert client.post(path, json=extension).json()["template_id"] == imported.json()["template_id"]

        applied = client.post(f'{path}/{imported.json()["template_id"]}/apply', json={})
        assert applied.status_code == 201, applied.text
        assert all(agent["model_profile"] is None for agent in client.get(base + "/agents").json())

        upgrade = deepcopy(extension)
        upgrade["portable"]["manifest"]["version"] = "1.1.0"
        upgrade["portable"]["definition"]["roles"][0]["title"] = "Editor"
        revised = client.post(path, json=upgrade).json()
        assert revised["action"] == "revise"
        response = client.post(path, json={**upgrade, "expected_plan_sha256": revised["plan_sha256"]})
        assert response.status_code == 201, response.text
        assert response.json()["version"] == 2
        assert {agent["role"] for agent in client.get(base + "/agents").json()} == {"Writer", "Reviewer"}


@pytest.mark.parametrize("overrides", [
    {"core": "1.0.0"},
    {"id": "spaces are invalid"},
    {"version": "01.0.0"},
    {"scope": "global"},
    {"required_role": "viewer"},
    {"endpoint": "https://example.invalid"},
    {"execution": "script"},
    {"grants": ["deploy"]},
])
def test_blueprint_rejects_unsupported_contracts(overrides, organization_app):
    extension = example_blueprint()
    extension["portable"]["manifest"].update(overrides)
    with TestClient(organization_app) as client:
        path = org(workspace(client)) + "/templates"
        assert client.post(path, json=extension).status_code == 422
        assert all(row["builtin"] for row in client.get(path).json())


def test_portable_template_import_reviews_revisions_and_preserves_existing_team(organization_app):
    with TestClient(organization_app) as client:
        base = org(workspace(client))
        path = base + "/templates"
        other = org(workspace(client, "Other workspace")) + "/templates"
        builtin = next(template for template in client.get(path).json() if template["id"] == "team")
        portable = portable_template(builtin["definition"])
        initial = client.post(path, json={"portable": portable}).json()
        assert initial["action"] == "create" and initial["version"] == 1
        assert all(template["builtin"] for template in client.get(path).json())
        confirm = {"portable": portable, "expected_plan_sha256": initial["plan_sha256"]}
        assert client.post(other, json=confirm).status_code == 409
        response = client.post(path, json=confirm)
        assert response.status_code == 201, response.text
        tid = response.json()["template_id"]
        assert client.post(path, json=confirm).json() == {"action": "existing", "template_id": tid, "version": 1}

        team = client.post(f"{path}/{tid}/apply", json={}).json()
        agent_id = team["agent_ids"]["lead"]
        edited = client.put(f"{base}/agents/{agent_id}", json={
            "expected_version": 1, "role": "Custom lead", "capabilities": ["custom"], "enabled": False,
        })
        assert edited.status_code == 200, edited.text

        revised = deepcopy(portable)
        revised["definition"]["roles"][0]["title"] = "Support Lead"
        review = client.post(path, json={"portable": revised}).json()
        assert review["action"] == "revise" and review["version"] == 2
        assert review["changes"] == [{
            "field": "Role lead", "before": {"title": "Team Lead", "capabilities": ["coordination"], "skills": []},
            "after": {"title": "Support Lead", "capabilities": ["coordination"], "skills": []},
        }]
        changed = deepcopy(revised)
        changed["definition"]["team_name"] = "Changed after review"
        confirmation = {"portable": revised, "expected_plan_sha256": review["plan_sha256"]}
        assert client.post(path, json={**confirmation, "portable": changed}).status_code == 409

        intervening = {**portable["definition"], "team_name": "New draft"}
        assert client.post(f"{path}/{tid}/revise", json={"definition": intervening, "expected_version": 1}).status_code == 201
        assert client.post(path, json=confirmation).status_code == 409
        review = client.post(path, json={"portable": revised}).json()
        outcome = client.post(path, json={**confirmation, "expected_plan_sha256": review["plan_sha256"]})
        assert outcome.status_code == 201 and outcome.json()["version"] == 3
        assert next(item for item in client.get(base + "/agents").json() if item["id"] == agent_id) == edited.json()
        assert client.get(base + "/teams").json()[0]["name"] == portable["definition"]["team_name"]
        assert client.post(path, json={"portable": portable}).json()["template_id"] == tid
        assert sorted(item["version"] for item in client.get(path).json() if not item["builtin"]) == [1, 2, 3]
        assert all(template["builtin"] for template in client.get(other).json())


def test_portable_template_import_rejects_unknown_fields_and_invalid_reporting(organization_app):
    with TestClient(organization_app) as client:
        path = org(workspace(client)) + "/templates"
        portable = portable_template({"name": "Review Pod", "team_name": "Review"})
        for invalid in [
            {**portable, "format": "unsupported"},
            {**portable, "provider_token": "never-reflect-this"},
            {**portable, "definition": {**portable["definition"], "credential": "never-reflect-this"}},
            {**portable, "definition": {**portable["definition"], "roles": [
                {"key": "qa", "title": "Reviewer", "model_profile": "private-model"}
            ]}},
            {**portable, "definition": {**portable["definition"], "roles": [
                {"key": "one", "title": "First"}, {"key": "two", "title": "Second"}
            ], "edges": [
                {"source": "one", "target": "two", "kind": "reports_to"},
                {"source": "two", "target": "one", "kind": "reports_to"},
            ]}},
        ]:
            response = client.post(path, json={"portable": invalid})
            assert response.status_code == 422, response.text
            assert "never-reflect-this" not in response.text
        ambiguous = client.post(path, json={"portable": None, "definition": portable["definition"]})
        assert ambiguous.status_code == 422
        assert all(template["builtin"] for template in client.get(path).json())


def prepare_team_upgrade(client):
    base = org(workspace(client))
    path = base + "/templates"
    definition = {
        "name": "Support playbook", "team_name": "Support team",
        "roles": [{"key": "lead", "title": "Team lead", "capabilities": ["triage"]},
                  {"key": "retire", "title": "Earlier role"}],
    }
    original = client.post(path, json={"definition": definition}).json()
    applied = client.post(f"{path}/{original['id']}/apply", json={})
    assert applied.status_code == 201, applied.text
    incoming = deepcopy(definition)
    incoming["roles"] = [
        {**incoming["roles"][0], "title": "Support lead"},
        {"key": "helper", "title": "Support specialist", "capabilities": ["support"]},
    ]
    incoming["edges"] = [{"source": "helper", "target": "lead", "kind": "reports_to"}]
    next_version = client.post(f"{path}/{original['id']}/revise", json={
        "definition": incoming, "expected_version": 1,
    })
    assert next_version.status_code == 201, next_version.text
    return base, path, original, applied.json(), next_version.json()


def test_team_template_upgrade_merges_nonoverlapping_changes_and_replays_once(organization_app):
    with TestClient(organization_app) as client:
        base, path, original, team, next_version = prepare_team_upgrade(client)
        team_id = team["team_id"]
        lead = team["agent_ids"]["lead"]
        retired = team["agent_ids"]["retire"]
        assert client.put(base + f"/teams/{team_id}", json={"name": "My support"}).status_code == 200
        edited = {"role": "Team lead", "capabilities": ["manual"], "skills": ["custom"],
                  "enabled": False, "model_profile": "Existing settings"}
        assert client.put(base + f"/agents/{lead}", json={**edited, "expected_version": 1}).status_code == 200
        source = client.get(base + "/teams").json()[0]["template"]
        assert source == {"name": "Support playbook", "version": 1}
        apply = f"{path}/{next_version['id']}/apply"
        body = {"upgrade_team_id": team_id}
        assert client.post(apply, json=body).status_code == 409
        original_plan = client.post(apply, json={**body, "dry_run": True}).json()
        assert original_plan["team_name"] == "My support" and not original_plan["conflicts"]
        assert {change["action"] for change in original_plan["upgrade"]["changes"]} == {"update", "add", "retain_member"}
        assert len(client.get(base + "/agents").json()) == 2
        assert client.put(base + f"/agents/{lead}", json={**edited, "skills": ["new-manual"],
                                                          "expected_version": 2}).status_code == 200
        assert client.post(apply, json={**body, "expected_plan_sha256": original_plan["plan_sha256"]}).status_code == 409

        fresh = client.post(apply, json={**body, "dry_run": True}).json()
        confirmation = {**body, "expected_plan_sha256": fresh["plan_sha256"]}
        first = client.post(apply, json=confirmation)
        assert first.status_code == 200, first.text
        assert client.post(apply, json=confirmation).json() == first.json()
        ids = first.json()["agent_ids"]
        assert ids["lead"] == lead and set(ids) == {"lead", "helper"}
        current = client.get(base + "/teams").json()[0]
        assert current["template"]["version"] == 2
        assert set(current["member_ids"]) == {lead, retired, ids["helper"]}
        agent = next(agent for agent in client.get(base + "/agents").json() if agent["id"] == lead)
        assert agent["role"] == "Support lead" and agent["capabilities"] == ["manual"] and agent["skills"] == ["new-manual"]
        assert agent["model_profile"] == "Existing settings" and not agent["enabled"]
        assert len(client.get(base + "/relations").json()) == 1
        assert client.post(f"{path}/{original['id']}/apply", json={**body, "dry_run": True}).status_code == 409


def test_team_upgrade_refuses_conflicting_role_or_unproven_lineage(organization_app):
    with TestClient(organization_app) as client:
        base, path, _, team, next_version = prepare_team_upgrade(client)
        team_id = team["team_id"]
        lead = team["agent_ids"]["lead"]
        apply = f"{path}/{next_version['id']}/apply"
        assert client.put(base + f"/agents/{lead}", json={"expected_version": 1, "role": "Manual title"}).status_code == 200
        plan = client.post(apply, json={"upgrade_team_id": team_id, "dry_run": True}).json()
        conflict = next(change for change in plan["upgrade"]["changes"] if change["action"] == "conflict")
        assert conflict["before"] == "Manual title" and conflict["after"] == "Support lead"
        assert client.post(apply, json={"upgrade_team_id": team_id,
                                       "expected_plan_sha256": plan["plan_sha256"]}).status_code == 409
        another = client.post(base + "/teams", json={"name": "Manual team"}).json()
        assert client.post(apply, json={"upgrade_team_id": another["id"], "dry_run": True}).status_code == 409
        foreign = org(workspace(client, "Other company"))
        outsider = client.post(foreign + "/teams", json={"name": "Outside team"}).json()
        assert client.post(apply, json={"upgrade_team_id": outsider["id"], "dry_run": True}).status_code == 404
        assert len(client.get(base + "/agents").json()) == 2


def test_team_upgrade_preserves_relationships_and_shared_profiles(organization_app):
    with TestClient(organization_app) as client:
        base, path, original, team, next_version = prepare_team_upgrade(client)
        shared_team = client.post(base + "/teams", json={"name": "Shared team"}).json()
        lead = team["agent_ids"]["lead"]
        membership = f"{base}/teams/{shared_team['id']}/members"
        assert client.post(membership, json={"agent_id": lead}).status_code == 201
        body = {"upgrade_team_id": team["team_id"]}
        apply = f"{path}/{next_version['id']}/apply"
        plan = client.post(apply, json={**body, "dry_run": True}).json()
        assert any("shared" in item for item in plan["conflicts"])
        assert client.delete(membership + "/" + lead).status_code == 204
        plan = client.post(apply, json={**body, "dry_run": True}).json()
        assert client.post(apply, json={**body, "expected_plan_sha256": plan["plan_sha256"]}).status_code == 200
        earlier = client.post(f"{path}/{next_version['id']}/revise", json={
            "expected_version": 2, "definition": {**original["definition"], "roles": next_version["definition"]["roles"]},
        }).json()
        later = f"{path}/{earlier['id']}/apply"
        check = client.post(later, json={**body, "dry_run": True}).json()
        assert any("existing relationship" in item for item in check["conflicts"])
        assert client.post(later, json={**body, "expected_plan_sha256": check["plan_sha256"]}).status_code == 409
        edges = client.get(base + "/relations").json()
        assert len(edges) == 1
        assert client.delete(base + "/relations/" + edges[0]["id"]).status_code == 204
        check = client.post(later, json={**body, "dry_run": True}).json()
        assert not check["conflicts"]
        assert client.post(later, json={**body, "expected_plan_sha256": check["plan_sha256"]}).status_code == 200
        assert not client.get(base + "/relations").json()


@pytest.mark.skipif(not os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL"), reason="Disposable API role URL is required")
def test_concurrent_team_upgrade_reuses_the_same_role_profiles(monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with TestClient(create_app(os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])) as client:
        base, path, _, team, next_version = prepare_team_upgrade(client)
        apply = f"{path}/{next_version['id']}/apply"
        body = {"upgrade_team_id": team["team_id"]}
        digest = client.post(apply, json={**body, "dry_run": True}).json()["plan_sha256"]
        confirmation = {**body, "expected_plan_sha256": digest}
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda _: client.post(apply, json=confirmation), range(2)))
        assert [response.status_code for response in results] == [200, 200]
        assert results[0].json() == results[1].json()
        assert len(client.get(base + "/agents").json()) == 3


@pytest.mark.skipif(not os.getenv("AGENTIC_COMPANY_TEST_DB_API_URL"), reason="Disposable API role URL is required")
def test_concurrent_portable_import_saves_one_template_revision(monkeypatch):
    monkeypatch.setenv("AGENTIC_COMPANY_DB_BOOTSTRAP", "false")
    monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE", "agentic_company_api")
    with TestClient(create_app(os.environ["AGENTIC_COMPANY_TEST_DB_API_URL"])) as client:
        path = org(workspace(client)) + "/templates"
        portable = portable_template({"name": "Review Pod", "team_name": "Review"})
        plan = client.post(path, json={"portable": portable}).json()
        confirmation = {"portable": portable, "expected_plan_sha256": plan["plan_sha256"]}
        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(lambda _: client.post(path, json=confirmation), range(2)))
        assert sorted(response.status_code for response in responses) == [200, 201]
        assert responses[0].json()["template_id"] == responses[1].json()["template_id"]
        assert len([item for item in client.get(path).json() if not item["builtin"]]) == 1


def test_auto_consult_chooses_capable_specialist_with_declared_relation(organization_app):
    with TestClient(organization_app) as client:
        wid = workspace(client, "Router Test")
        base = org(wid)
        def create(name, capabilities):
            result = client.post(base + "/agents", json={
                "name": name, "role": name, "capabilities": capabilities,
            })
            assert result.status_code == 201
            return result.json()["id"]
        dev = create("Developer", ["coding"])
        general = create("General Researcher", ["research", "debug"])
        preferred = create("Preferred Researcher", ["research", "debug"])
        create("QA", ["review"])
        assert client.post(base + "/relations", json={
            "source_id": dev, "target_id": preferred, "kind": "consults"
        }).status_code == 201
        route = {
            "request_key": "auto-research-001",
            "from_agent_id": dev,
            "required_capabilities": ["research", "debug"],
            "purpose": "Find why WooCommerce checkout response is failing",
            "expected_result": "Provide a bounded diagnosis with specific next steps",
        }
        first = client.post(base + "/collaborations/auto-consult", json=route)
        assert first.status_code == 201, first.text
        answer = first.json()
        assert answer["to_agent_id"] == preferred
        assert answer["kind"] == "consult" and answer["state"] == "pending"
        assert client.post(base + "/collaborations/auto-consult", json=route).json()["id"] == answer["id"]
        run = client.get(base + "/collaborations/" + answer["id"] + "/run")
        assert run.json()["state"] == "queued"
        assert client.post(base + "/collaborations/auto-consult", json={
            **route, "purpose": "A different question reusing the same key",
        }).status_code == 409
        assert client.get(base + "/collaborations").status_code == 200
        assert general != preferred


def test_auto_consult_rejects_missing_skill_disabled_agent_and_cross_workspace(organization_app):
    with TestClient(organization_app) as client:
        wid = workspace(client, "Primary")
        other = workspace(client, "Secondary")
        base = org(wid)
        dev = client.post(base + "/agents", json={
            "name": "Developer", "role": "Developer", "capabilities": ["coding"],
        }).json()["id"]
        foreign = client.post(org(other) + "/agents", json={
            "name": "Foreign Specialist", "role": "Researcher", "capabilities": ["research"],
        }).json()["id"]
        route = {
            "request_key": "auto-router-safe-002",
            "from_agent_id": dev, "required_capabilities": ["research"],
            "purpose": "Diagnose a failing API integration without guessing",
            "expected_result": "Explain likely causes, next steps, and uncertainty",
        }
        assert client.post(base + "/collaborations/auto-consult", json=route).status_code == 409
        local = client.post(base + "/agents", json={
            "name": "Researcher", "role": "Researcher", "capabilities": ["research"],
        }).json()
        assert client.put(base + "/agents/" + local["id"], json={
            "expected_version": 1, "role": "Researcher",
            "capabilities": ["research"], "skills": [], "enabled": False,
        }).status_code == 200
        assert client.post(base + "/collaborations/auto-consult", json=route).status_code == 409
        assert client.post(base + "/collaborations/auto-consult", json={
            **route, "required_capabilities": ["research", "research"],
        }).status_code == 422
        assert client.post(base + "/collaborations/auto-consult", json={
            **route, "required_capabilities": ["research\nunsafe"],
        }).status_code == 422
        assert client.get(org(other) + "/collaborations").json() == []
        assert foreign != local["id"]


def test_auto_consult_respects_parent_lineage_and_hop_budget(organization_app):
    with TestClient(organization_app) as client:
        wid = workspace(client, "Nested")
        base = org(wid)
        ids = {}
        for name in ["Developer", "Researcher", "Analyst", "Expert", "More"]:
            ids[name] = client.post(base + "/agents", json={
                "name": name, "role": name, "capabilities": ["research"],
            }).json()["id"]
        first = client.post(base + "/collaborations", json={
            "request_key": "nest-first-consult",
            "from_agent_id": ids["Developer"], "to_agent_id": ids["Researcher"],
            "kind": "consult", "purpose": "Study a payment regression in the checkout",
            "expected_result": "Return a safe diagnostic or stated uncertainty",
        }).json()
        second_payload = {
            "request_key": "nest-second-consult",
            "parent_id": first["id"], "from_agent_id": ids["Researcher"],
            "required_capabilities": ["research"], "purpose": "Investigate alternate payment flow behaviors",
            "expected_result": "Return a concrete, bounded follow-up investigation",
        }
        second = client.post(base + "/collaborations/auto-consult", json=second_payload)
        assert second.status_code == 201
        assert second.json()["to_agent_id"] not in {ids["Developer"], ids["Researcher"]}
        third_payload = {
            "request_key": "nest-third-consult", "parent_id": second.json()["id"],
            "from_agent_id": second.json()["to_agent_id"],
            "required_capabilities": ["research"], "purpose": "Inspect a remaining ambiguity in the plan",
            "expected_result": "Provide the final bounded specialist recommendation",
        }
        third = client.post(base + "/collaborations/auto-consult", json=third_payload)
        assert third.status_code == 201
        exhausted = client.post(base + "/collaborations/auto-consult", json={
            **third_payload, "request_key": "nest-fourth-consult",
            "parent_id": third.json()["id"], "from_agent_id": third.json()["to_agent_id"],
        })
        assert exhausted.status_code == 409
