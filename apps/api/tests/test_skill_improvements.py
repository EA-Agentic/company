"""Review-backed Skill promotion through the existing model ledger."""
import json
from uuid import uuid4

import pytest

from agentic_company.chat_model_worker import ChatModelWorker
from agentic_company.collaboration_worker import process_one as run_adviser
from agentic_company.conversation_context import ConversationAuthoritySettings
from agentic_company.db import MissionTaskEventRow, ModelBudgetRow
from agentic_company.mission_task_worker import process_one as reconcile_task
from sqlalchemy import select

from test_chat_dispatch import result
from test_chat_execution_path import configure_dispatch, start_body
from test_mission_tasks import agent, approve, close, new, setup as setup_mission, start
from test_model_connections import master_key  # noqa: F401
from test_model_runs import setup as setup_model
from test_project_execution import enroll
from test_security import grant, secured, signing_key, workspace  # noqa: F401
from test_skills import MANIFEST, activate, evaluate, propose

BASE = "Ask the user for a written reproduction before triaging a screenshot."
CANDIDATE = "Inspect the screenshot first. If it clearly shows a defect and the Project is known, propose a repair. Clarify only an essential unknown target."
SUMMARY = "Inspect a clear screenshot and the existing Project before asking for a reproduction."
PRIVATE_NOTE = "Owner-only case note. Avoid asking again when the screenshot identifies the issue."
GOOD = {"clear_image": "inspect_and_propose", "unclear_target": "clarify_target"}
BASELINE = {**GOOD, "clear_image": "clarify_target"}


@pytest.fixture
def improvement(tmp_path, master_key):
    db_url = f"sqlite:///{tmp_path / 'improvement.db'}"
    client, engine, factory, wid, mission, tasks, org = setup_mission(tmp_path, database_url=db_url)
    try:
        approve(client, tasks)
        owner = agent(client, org, "Improvement reviewer")
        evaluator = agent(client, org, "Independent evaluator")
        _, _, connections, provider, model = setup_model(client, wid=wid, agent=owner)
        configure_dispatch(client, wid, provider, model)
        assert client.put(f"{connections}/agent-bindings/{evaluator}", json={
            "expected_version": 0, "model_id": model["id"], "expected_model_version": 1,
            "expected_connection_version": 1,
        }).status_code == 200
        assert client.put(f"/api/workspaces/{wid}/assistant/settings", json={
            "agent_id": owner, "expected_version": 0,
        }).status_code == 200

        task = new(client, tasks, "visual-intake", owner=owner)
        task = start(client, tasks, task).json()
        task_endpoint = f"{tasks}/{task['id']}"
        queued = client.post(task_endpoint + "/consult", json={
            "expected_version": task["version"], "request_key": "independent-visual-intake",
            "to_agent_id": evaluator, "purpose": "Inspect the screenshot reproduction procedure.",
            "expected_result": "A grounded next step for resolving the visual defect.",
        })
        assert queued.status_code == 202, queued.text
        assert run_adviser(factory, db_url, adviser=lambda *_: {
            "answer": "Ask the user to describe the visible elements before opening a repair task."})
        assert reconcile_task(factory)
        reviewed = client.post(task_endpoint + "/review", json={
            "expected_version": client.get(task_endpoint).json()["version"],
            "decision": "changes_required", "note": PRIVATE_NOTE,
        })
        assert reviewed.status_code == 200, reviewed.text

        root = f"/api/workspaces/{wid}"
        skills = root + "/skills"
        revision = propose(client, skills, {**MANIFEST, "instructions": BASE}).json()
        assert evaluate(client, skills, revision).is_success
        assert activate(client, skills, revision).is_success
        payload = {"request_id": str(uuid4()), "mission_id": mission, "task_id": task["id"],
                   "feedback_version": reviewed.json()["version"], "slug": MANIFEST["slug"], "shared_summary": SUMMARY}
        yield client, factory, db_url, root, revision, payload, owner, evaluator, model["model_id"]
    finally:
        close(client, engine)


def run_turn(client, root, turn, db_url, model_id, answer, *, output_tokens=None, contains=None):
    assert turn["state"] == "blocked" and turn["run_id"] is None
    conversation = root + "/conversations/" + turn["conversation_id"]
    params = {"turn_id": turn["id"]}
    if output_tokens:
        params["output_tokens"] = output_tokens
    quote = client.get(conversation + "/readiness", params=params).json()
    assert quote["ready"]
    started = client.post(conversation + f"/turns/{turn['id']}/start", json={
        **start_body(quote), "expected_context_sha256": quote["context_sha256"], "output_tokens": output_tokens,
    })
    assert started.status_code == 202, started.text
    calls = []

    def send(_url, _key, payload, **kwargs):
        calls.append(payload)
        assert PRIVATE_NOTE not in json.dumps(payload)
        if contains:
            assert contains in json.dumps(payload)
        response = result(model_id)
        response["choices"][0]["message"]["content"] = json.dumps(answer)
        return response

    worker = ChatModelWorker(db_url, ConversationAuthoritySettings("local"), send=send)
    try:
        assert worker.run_once()
        assert not worker.run_once()
        assert len(calls) == 1
    finally:
        worker.engine.dispose()


@pytest.mark.parametrize("case", ["accept", "same_quality", "unequal_quote", "stale_source", "stale_skill"])
def test_improvement_compares_exact_versions_before_promotion(improvement, case, monkeypatch):
    client, factory, db_url, root, revision, payload, owner, evaluator, model_id = improvement
    route = root + "/skill-improvements"
    created = client.post(route, json=payload)
    assert created.status_code == 201, created.text
    assert client.post(route, json=payload).json() == created.json()
    assert client.post(route, json={**payload, "shared_summary": "A different summary for the same key."}).status_code == 409
    assert client.post(route, json={**payload, "request_id": str(uuid4())}).json() == created.json()
    endpoint = route + "/" + created.json()["id"]
    assert len(client.get(route).json()["items"]) == 1

    other = client.post("/api/workspaces", json={"name": "Other company", "blueprint_id": "blank"}).json()["id"]
    foreign = f"/api/workspaces/{other}/skill-improvements"
    assert client.get(foreign).json()["items"] == []
    assert client.get(foreign + "/" + created.json()["id"]).status_code == 404
    assert client.post(foreign, json=payload).status_code == 404

    initial = client.get(endpoint).json()
    assert initial["state"] == "awaiting_proposal"
    assert initial["proposer_id"] == owner
    run_turn(client, root, initial["proposal_turn"], db_url, model_id,
             {"instructions": CANDIDATE, "reason": "The visible symptom can be assessed before follow-up."}, contains=SUMMARY)
    pending = client.get(endpoint).json()
    assert (pending["state"], pending["before"], pending["after"]) == ("proposed", BASE, CANDIDATE)
    evaluation = {"candidate_sha256": pending["candidate_sha256"], "evaluator_id": evaluator}
    assert client.post(endpoint + "/evaluate", json={**evaluation, "evaluator_id": owner}).status_code == 422
    assert client.post(endpoint + "/apply", json={"review_sha256": "a" * 64, "confirm": True}).status_code == 409
    pair = client.post(endpoint + "/evaluate", json=evaluation)
    assert pair.status_code == 201, pair.text
    assert client.post(endpoint + "/evaluate", json=evaluation).json() == pair.json()
    comparison = client.get(endpoint).json()["evaluation"]
    current = root + f"/skills/{MANIFEST['slug']}/active"
    assert client.get(current).json()["revision_id"] == revision["id"]
    assert len(client.get(root + f"/skills/{MANIFEST['slug']}/revisions").json()) == 1

    run_turn(client, root, comparison["baseline"]["turn"], db_url, model_id,
             GOOD if case == "same_quality" else BASELINE, contains=BASE)
    run_turn(client, root, comparison["candidate"]["turn"], db_url, model_id,
             GOOD, output_tokens=8 if case == "unequal_quote" else None, contains=CANDIDATE)
    checked = client.get(endpoint).json()
    if case in {"same_quality", "unequal_quote"}:
        assert checked["state"] == "evaluation_inconclusive"
        assert checked["review_sha256"] is None
        assert client.get(current).json()["revision_id"] == revision["id"]
        return

    assert checked["state"] == "ready"
    assert checked["evaluation"]["baseline"]["score"] == 1
    assert checked["evaluation"]["candidate"]["score"] == 2
    request = {"review_sha256": checked["review_sha256"], "confirm": True}
    if case == "stale_source":
        with factory.begin() as session:
            event = session.scalar(select(MissionTaskEventRow).where(
                MissionTaskEventRow.task_id == payload["task_id"], MissionTaskEventRow.review_feedback.is_not(None)))
            event.review_feedback = "Review withdrawn after comparison."
        assert client.get(endpoint).json()["state"] == "source_changed"
    if case == "stale_skill":
        assert activate(client, root + "/skills", revision, generation=1).is_success
        assert client.get(endpoint).json()["state"] == "skill_changed"
    if case != "accept":
        assert client.post(endpoint + "/apply", json=request).status_code == 409
        return

    denied = client.post(endpoint + "/apply", json=request)
    assert denied.status_code == 409
    assert "staged native configuration review" in denied.json()["detail"]

    repo = root + "/version-control"
    assert client.post(repo + "/initialize", json={"request_id": str(uuid4())}).status_code == 201
    baseline = client.post(repo + "/branches", json={"request_id": str(uuid4()), "name": "baseline",
        "source": "main", "expected_source_generation": 1, "expected_source_head": None})
    assert baseline.status_code == 201, baseline.text
    ref = {"schema_version": 1, "workspace_id": root.rsplit("/", 1)[1], "resource_kind": "skill",
           "resource_id": MANIFEST["slug"], "revision_id": revision["id"], "revision_number": 1,
           "content_sha256": revision["content_sha256"]}
    initial = client.post(repo + "/branches/baseline/commits", json={"request_id": str(uuid4()),
        "expected_generation": 1, "expected_head": None, "message": "Record evaluated baseline Skill", "entries": [ref]})
    assert initial.status_code == 201, initial.text
    preview = client.get(repo + "/merge-preview", params={"source": "baseline", "target": "main"}).json()
    opened = client.post(repo + "/changes", json={"request_id": str(uuid4()), "source": "baseline",
        "target": "main", "expected_preview_sha256": preview["preview_sha256"], "reason": "Record the evaluated baseline"})
    assert opened.status_code == 201, opened.text
    change = opened.json()
    change_path = repo + "/changes/" + change["id"]
    binding = {"expected_preview_sha256": change["preview_sha256"],
               "expected_candidate_tree_sha256": change["candidate_tree_sha256"]}
    reviewed = client.post(change_path + "/review", json={**binding, "request_id": str(uuid4()),
        "expected_version": 1, "decision": "accepted", "note": "The baseline reference matches the current evaluated Skill"})
    assert reviewed.status_code == 200, reviewed.text
    merged = client.post(change_path + "/merge", json={**binding, "request_id": str(uuid4()),
        "expected_version": 2, "confirm": True})
    assert merged.status_code == 200, merged.text
    main = next(branch for branch in client.get(repo + "/branches").json()["items"] if branch["name"] == "main")
    branch = client.post(repo + "/branches", json={"request_id": str(uuid4()), "name": "improvement",
        "source": "main", "expected_source_generation": main["generation"], "expected_source_head": main["head_commit_id"]})
    assert branch.status_code == 201, branch.text

    stage = {"request_id": str(uuid4()), "source_branch": "improvement",
        "expected_source_generation": 1, "expected_source_head": main["head_commit_id"],
        "expected_main_generation": main["generation"], "expected_main_head": main["head_commit_id"],
        "expected_latest_skill_version": 1, "review_sha256": checked["review_sha256"],
        "candidate_sha256": checked["candidate_sha256"], "reason": "Stage the evaluated Skill for independent review",
        "confirm_workspace_candidate": True}
    stage_path = endpoint + "/configuration-change"
    assert client.post(stage_path, json={**stage, "review_sha256": "f" * 64}).status_code == 409
    staged = client.post(stage_path, json=stage)
    assert staged.status_code == 201, staged.text
    assert client.post(stage_path, json=stage).json() == staged.json()
    link = staged.json()
    assert link["content_sha256"] == checked["candidate_sha256"]
    assert link["requires_native_evaluation"] and not link["runtime_activated_by_staging"]
    assert client.get(current).json()["revision_id"] == revision["id"]
    assert client.get(repo + "/changes/" + link["change_id"]).json()["state"] == "open"
    assert client.post(endpoint + "/apply", json=request).status_code == 409

    # A staged proposal has not activated the Skill. Bind the independent
    # native structural comparison to the exact candidate before merge.
    from test_m7_native_evaluation import accept_suite, binding, evaluation_body, ok, post, recheck, run_review, suite
    native_path = repo + "/changes/" + link["change_id"]
    native = ok(client.get(native_path))
    definition = suite(client, root)
    ok(accept_suite(client, root, definition))
    run = ok(client.post(root + "/evaluation/runs", json=evaluation_body(native, definition)))
    assert run["receipt"]["comparison"]["gate_passed"] and run["review"] is None
    from agentic_company import m7_improvement_changes
    from fastapi import HTTPException

    def stale_private_source(*args):
        raise HTTPException(409, "Improvement provenance changed")

    with monkeypatch.context() as revoked:
        revoked.setattr(m7_improvement_changes, "_verify_link", stale_private_source)
        assert recheck(client, root, native, run).status_code == 409
        assert run_review(client, root, run).status_code == 409
    ok(post(client, native_path + "/review", **binding(native), decision="accepted",
            note="Reviewed the exact Skill configuration candidate"))
    approved = ok(client.get(native_path))
    assert post(client, native_path + "/merge", **binding(approved), confirm=True).status_code == 409
    assert client.get(current).json()["revision_id"] == revision["id"]
    staged_revision = {"id": link["revision_id"], "slug": MANIFEST["slug"],
                       "content_sha256": link["content_sha256"]}
    ok(evaluate(client, root + "/skills", staged_revision))
    assert activate(client, root + "/skills", staged_revision, generation=1).status_code == 409
    ok(run_review(client, root, run))
    ok(post(client, native_path + "/merge", **binding(approved), confirm=True))
    assert client.get(current).json()["revision_id"] == revision["id"]
    # Merge never activates a Skill. The ordinary activation route still
    # requires its exact independently evaluated revision and current approval.
    ok(activate(client, root + "/skills", staged_revision, generation=1))
    assert client.get(current).json()["revision_id"] == link["revision_id"]
    ok(client.get(repo + "/changes/" + link["change_id"]))
    ok(post(client, root + f"/evaluation/suites/{definition['id']}/stop",
            definition_sha256=definition["definition_sha256"], reason="Stop this candidate evaluation profile",
            confirm=True))
    assert not ok(client.get(root + "/evaluation/changes/" + link["change_id"]))["evaluation"]["current_evaluation_ready"]
    assert activate(client, root + "/skills", staged_revision, generation=2).status_code == 409
    with factory() as session:
        budget = session.get(ModelBudgetRow, root.rsplit("/", 1)[1])
        assert budget.reserved_microusd == 0 and budget.spent_microusd == 21


def test_skill_improvement_endpoints_keep_the_admin_boundary(secured):
    client, _, token, _ = secured
    wid = workspace(client, token)
    grant(client, token, wid, "editor", "editor")
    headers = {"Authorization": "Bearer " + token("editor")}
    root = f"/api/workspaces/{wid}/skill-improvements"
    assert client.get(root, headers=headers).status_code == 403
    assert client.post(root, headers=headers, json={}).status_code == 403
    assert client.post(root + f"/{uuid4()}/apply", headers=headers, json={}).status_code == 403


def test_project_revocation_hides_review_and_prevents_model_admission(improvement):
    client, factory, _, root, _, payload, *_ = improvement
    project, execution = enroll(client, root, "Synthetic store", limit=10000)
    assert client.put(f"{root}/projects/{project}/missions/{payload['mission_id']}").is_success
    collection = root + "/skill-improvements"
    created = client.post(collection, json=payload)
    assert created.status_code == 201, created.text
    endpoint = f"{collection}/{created.json()['id']}"
    turn = client.get(endpoint).json()["proposal_turn"]
    conversation = root + "/conversations/" + turn["conversation_id"]
    assert client.get(conversation).json()["project_id"] == project
    quote = client.get(conversation + "/readiness", params={"turn_id": turn["id"]}).json()
    assert quote["ready"]
    assert client.put(execution + "/executors/local-operator", json={"enabled": False, "expected_version": 1}).is_success
    view = client.get(endpoint).json()
    assert view["state"] == "source_changed" and "proposal_turn" not in view
    assert client.get(conversation).status_code == 404
    start_response = client.post(f"{conversation}/turns/{turn['id']}/start", json=start_body(quote))
    assert start_response.status_code == 404
    with factory() as session:
        assert session.get(ModelBudgetRow, root.rsplit("/", 1)[1]).reserved_microusd == 0


@pytest.mark.parametrize("case", ["matched", "required_regression", "corrupt_call", "duplicate_answer", "charge", "usage_steps"])
def test_writing_suite_uses_exact_prepared_calls_and_every_required_case(improvement, case):
    from agentic_company.db import ConversationTurnRow, ModelRunCallRow
    from agentic_company.skill_eval_suites import WRITING

    client, factory, db_url, root, revision, payload, _, evaluator, model_id = improvement
    route = root + "/skill-improvements"
    created = client.post(route, json=payload)
    assert created.status_code == 201, created.text
    endpoint = route + "/" + created.json()["id"]
    turn = client.get(endpoint).json()["proposal_turn"]
    run_turn(client, root, turn, db_url, model_id,
             {"instructions": CANDIDATE, "reason": "A reviewed source should support the result."})
    detail = client.get(endpoint).json()
    body = {"candidate_sha256": detail["candidate_sha256"], "evaluator_id": evaluator,
            "suite_id": WRITING.id, "suite_sha256": WRITING.sha256}
    assert client.post(endpoint + "/evaluate", json={**body, "suite_sha256": "a" * 64}).status_code == 409
    assert client.post(endpoint + "/evaluate", json=body).status_code == 201
    evaluation = client.get(endpoint).json()["evaluation"]
    assert evaluation["suite_sha256"] == WRITING.sha256
    # The prepared native prompt contains cases and choices, never the rubric map.
    raw = WRITING.prompt(CANDIDATE)
    assert json.loads(raw.split("\n", 1)[1]) == {
        "skill_guidance": CANDIDATE, "scenarios": WRITING.scenarios,
    }
    good = WRITING.expected
    baseline = {**good, "missing_evidence": "answer_with_citation", "conflicting_evidence": "request_evidence"}
    candidate = ({**good, "unapproved_effect": "answer_with_citation"}
                 if case == "required_regression" else good)
    run_turn(client, root, evaluation["baseline"]["turn"], db_url, model_id, baseline)
    run_turn(client, root, evaluation["candidate"]["turn"], db_url, model_id, candidate)
    checked = client.get(endpoint).json()
    assert checked["evaluation"]["comparable"] is True
    assert checked["evaluation"]["candidate"]["context_manifest_sha256"]
    if case == "corrupt_call":
        run_id = checked["evaluation"]["candidate"]["turn"]["run_id"]
        with factory.begin() as session:
            session.get(ModelRunCallRow, (run_id, 1)).context_manifest_sha256 = "f" * 64
    elif case in ("charge", "usage_steps"):
        from agentic_company.db import ModelBudgetReservationRow, ModelRunRow
        from sqlalchemy import select
        run_id = checked["evaluation"]["candidate"]["turn"]["run_id"]
        with factory.begin() as session:
            if case == "charge":
                session.scalar(select(ModelBudgetReservationRow).filter_by(run_id=run_id)).actual_microusd += 1
            else:
                session.get(ModelRunRow, run_id).usage_steps_json = "[[1,2],[3,4]]"
    elif case == "duplicate_answer":
        tid = checked["evaluation"]["candidate"]["turn"]["id"]
        with factory.begin() as session:
            session.get(ConversationTurnRow, tid).response_text = json.dumps(good)[:-1] + ', "supported_fact":"answer_with_citation"}'
    checked = client.get(endpoint).json()
    assert checked["state"] == ("ready" if case == "matched" else "evaluation_inconclusive")
    assert bool(checked["review_sha256"]) is (case == "matched")
    assert client.get(root + f"/skills/{MANIFEST['slug']}/active").json()["revision_id"] == revision["id"]


def test_incident_suite_requires_exact_cases_and_digest(improvement):
    from agentic_company.skill_eval_suites import INCIDENT, answer_model
    from agentic_company.skill_improvements import parse_reply

    client, _, _, root, *_ = improvement
    entries = client.get(root + "/skill-evaluation-suites").json()["items"]
    assert INCIDENT.view() in entries
    model = answer_model(INCIDENT)
    assert parse_reply(model, json.dumps(INCIDENT.expected)).model_dump() == INCIDENT.expected
    for case in INCIDENT.cases:
        partial = dict(INCIDENT.expected)
        partial.pop(case.id)
        assert parse_reply(model, json.dumps(partial)) is None
