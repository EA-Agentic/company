"""Exercise native continuation with synthetic state in disposable acceptance databases."""
from contextlib import contextmanager
from uuid import uuid4

import pytest

from agentic_company import chat_run_preparation
from agentic_company.call_context import authorized_call_contexts
from agentic_company.db import ConversationRow, ConversationTurnRow, ModelBudgetRow, ModelRunCallRow, ModelRunRow
from agentic_company.model_runs import ModelRunError
from agentic_company.native_continuations import ResumeBoundaryError, build_resume_checkpoint, verify_resume_boundary
from agentic_company.project_scope_models import ProjectRunRow
from agentic_company.provider_egress import ProviderEgressError
from agentic_company.tool_models import ToolInvocationRow
from test_model_connections import master_key  # noqa: F401
from test_project_execution import enroll, thread
from test_run_capabilities import admission, answer, bundle, dispatch, proposal, queue  # noqa: F401


def paused(fixture):
    parent = queue(fixture, fixture["grants"])
    sent = []
    def transport(*_args, **_kwargs):
        sent.append(True)
        if len(sent) == 1:
            return proposal(fixture)
        assert fixture["client"].post(fixture["path"]+"/run/pause").status_code == 200
        raise ProviderEgressError("PROVIDER_NOT_SENT", outcome_unknown=False)
    dispatch(fixture, parent, transport)
    assert len(sent) == 2
    with fixture["factory"]() as session:
        assert session.get(ModelRunRow, parent).state == "paused"
    return parent


def snapshot(fixture):
    wid = fixture["wid"]
    with fixture["factory"]() as session:
        budget = session.get(ModelBudgetRow, wid)
        return (session.query(ModelRunRow).filter_by(workspace_id=wid).count(),
                session.query(ModelRunCallRow).filter_by(workspace_id=wid).count(),
                session.query(ToolInvocationRow).filter_by(workspace_id=wid).count(),
                session.query(ConversationTurnRow).filter_by(workspace_id=wid)
                .filter(ConversationTurnRow.response_text.is_not(None)).count(),
                budget.reserved_microusd, budget.spent_microusd)


@contextmanager
def temporary_fields(fixture, changes):
    # Seed an inconsistent synthetic record with the API fixture role. Verification
    # runs in a separate connection with the normal worker role. Restore every row.
    factory = fixture["client"].app.state.security.factory
    original = []
    with factory.begin() as s:
        for cls, key, fields in changes:
            row = s.get(cls, key)
            original.append((cls, key, {name: getattr(row, name) for name in fields}))
            for name, value in fields.items():
                setattr(row, name, value)
            s.flush()
    try:
        yield
    finally:
        with factory.begin() as s:
            for cls, key, fields in reversed(original):
                row = s.get(cls, key)
                for name, value in fields.items():
                    setattr(row, name, value)
                s.flush()


def require_unavailable(fixture, child, *, project=None):
    with fixture["factory"]() as s:
        run = s.get(ModelRunRow, child)
        with pytest.raises(ResumeBoundaryError):
            verify_resume_boundary(s, run, project_id=project)
        call = s.get(ModelRunCallRow, (child, 1))
        if call:
            contexts = authorized_call_contexts(s, run, [call], {"state":"current","scope":{"project_id":project}})
            assert len(contexts) == 1 and contexts[0]["availability"] == "unavailable"
            assert "resume_checkpoint_sha256" not in contexts[0]


def test_admission_failure_rolls_back_staged_child_and_allocation(bundle, monkeypatch):
    parent = paused(bundle)
    body = admission(bundle, bundle["grants"])
    before = snapshot(bundle)
    staged = []
    def refuse_link(session, _settings, _actor, _wid, _cid, _tid, run_id):
        run = session.get(ModelRunRow, run_id)
        staged.append(run.resume_from_run_id)
        assert verify_resume_boundary(session, run, allow_pending_link=True).run_id == parent
        with pytest.raises(ResumeBoundaryError):
            verify_resume_boundary(session, run)
        raise ModelRunError("RESUME_REVIEW_REQUIRED")
    with monkeypatch.context() as patch:
        patch.setattr(chat_run_preparation, "link_queued_run", refuse_link)
        assert bundle["client"].post(bundle["path"]+"/start", json=body).status_code == 409
    assert staged == [parent] and snapshot(bundle) == before
    retried = bundle["client"].post(bundle["path"]+"/start", json=body)
    repeated = bundle["client"].post(bundle["path"]+"/start", json=body)
    assert retried.status_code == repeated.status_code == 202
    assert retried.json()["run_id"] == repeated.json()["run_id"]


@pytest.mark.parametrize("group", ["scope", "pins", "history", "lineage"])
def test_inspection_requires_current_checkpoint(bundle, group):
    parent = paused(bundle)
    child = queue(bundle, bundle["grants"])
    assert dispatch(bundle, child, lambda *_args, **_kw: answer(bundle["model"])).state == "completed"
    turn = bundle["turn"]
    cid = bundle["path"].split("/")[-3]
    with bundle["factory"]() as s:
        root, run = s.get(ModelRunRow, parent), s.get(ModelRunRow, child)
        checkpoint = verify_resume_boundary(s, run)
        assert checkpoint.sha256 == build_resume_checkpoint(s, root).sha256
        receipt = checkpoint.receipts[0].id
        historical = [(row.context_manifest_sha256, row.context_manifest_json) for row in checkpoint.calls]
        call = s.get(ModelRunCallRow,(child,1))
        assert authorized_call_contexts(s, run, [call], {"state":"current"})[0]["availability"] == "current"
    if group == "scope":
        other_agent = bundle["client"].post(f"/api/workspaces/{bundle['wid']}/organization/agents",
                                            json={"name":"Alternate profile","role":"Research"}).json()["id"]
        variants = [[(ConversationRow,cid,{"owner_principal_id":"other-fixture-owner"})],
                    [(ConversationRow,cid,{"agent_id":other_agent})],
                    [(ConversationTurnRow,turn,{"request_key":str(uuid4())})]]
        require_unavailable(bundle, child, project=str(uuid4()))
    elif group == "pins":
        variants = [[(ModelRunRow,child,{name:value})] for name,value in [
            ("resume_checkpoint_sha256","0"*64), ("native_policy_sha256","0"*64),
            ("price_revision_id",None), ("capacity_revision_id",None), ("context_sha256","0"*64),
            ("prompt_skill_pins_json","[]"), ("budget_microusd",99999)]]
    elif group == "history":
        variants = [[(ModelRunCallRow,(parent,1),{"context_manifest_json":"{}"})],
                    [(ToolInvocationRow,receipt,{"result_json":"{}"})],
                    [(ModelRunCallRow,(parent,2),{"state":"started","finished_at":None})],
                    [(ModelRunCallRow,(parent,1),{"input_tokens":999})],
                    [(ModelRunCallRow,(parent,1),{"tool_invocation_id":None})]]
    else:
        root_path = f"/api/workspaces/{bundle['wid']}"
        path, tid, _ = thread(bundle["client"],root_path,bundle["agent"])
        other = dict(bundle, turn=tid, path=path+"/turns/"+tid, readiness=path+"/readiness")
        second = queue(other, other["grants"])
        with bundle["factory"]() as s:
            matching_key = s.get(ModelRunRow, child).request_key
        variants = [[(ModelRunRow,second,{"resume_from_run_id":parent,"resume_checkpoint_sha256":"0"*64})],
                    [(ConversationTurnRow,turn,{"run_id":None})],
                    [(ConversationTurnRow,turn,{"run_id":None}),
                     (ConversationTurnRow,tid,{"run_id":child,"request_key":matching_key})]]
    before = snapshot(bundle)
    for changes in variants:
        with temporary_fields(bundle, changes):
            require_unavailable(bundle, child)
            assert snapshot(bundle) == before
    with bundle["factory"]() as s:
        restored = verify_resume_boundary(s, s.get(ModelRunRow, child))
        assert [(row.context_manifest_sha256,row.context_manifest_json) for row in restored.calls] == historical


@pytest.mark.parametrize("fault", ["checkpoint", "orphan", "project-executor", "revoked-executor"])
def test_invalid_queued_child_never_sends_or_copies_output(bundle, fault):
    fixture = bundle.copy()
    if fault in {"project-executor","revoked-executor"}:
        root = f"/api/workspaces/{fixture['wid']}"
        project, execution = enroll(fixture["client"],root,"Checkpoint Project",limit=10000)
        path, turn, _ = thread(fixture["client"],root,fixture["agent"],project)
        grants = tuple(fixture["issue"](key,project=project) for key in ("knowledge.search","knowledge.artifact_excerpt"))
        fixture.update(grants=grants,path=path+"/turns/"+turn,turn=turn,readiness=path+"/readiness")
    parent = paused(fixture)
    child = queue(fixture, fixture["grants"])
    changes = []
    if fault == "checkpoint":
        changes = [(ModelRunRow,child,{"resume_checkpoint_sha256":"0"*64})]
    elif fault == "orphan":
        changes = [(ConversationTurnRow,fixture["turn"],{"run_id":parent})]
    elif fault == "project-executor":
        changes = [(ProjectRunRow,child,{"executor_version":999})]
    else:
        denied = fixture["client"].put(execution+"/executors/local-operator",json={"enabled":False,"expected_version":1})
        assert denied.status_code == 200
    before = snapshot(fixture)
    sent = []
    def transport(*_args, **_kwargs):
        sent.append(True)
        return answer(fixture["model"])
    with temporary_fields(fixture,changes):
        require_unavailable(fixture,child)
        if fault in {"checkpoint","orphan"}:
            reason = "NATIVE_POLICY_CHANGED" if fault == "checkpoint" else "CHAT_RUN_NOT_READY"
            with pytest.raises(ModelRunError,match=reason):
                dispatch(fixture,child,transport)
        else:
            dispatch(fixture,child,transport)
        after = snapshot(fixture)
        assert sent == [] and after[:4] == before[:4]
        assert after[4] <= before[4] and after[5] == before[5]



def test_legacy_reconfirmed_child_has_its_own_reservation(bundle, record_property):
    """Measure an unbundled resume separately from modern cumulative allowance."""
    grant = bundle["issue"]("knowledge.search", calls=5)
    def admit():
        ready = bundle["client"].get(bundle["readiness"], params={"turn_id":bundle["turn"],"tool_grant_id":grant}).json()
        assert ready["ready"]
        body = {"tool_grant_id":grant,"confirm_workspace_read":True,
                "confirm_max_reservation_microusd":ready["max_reservation_microusd"],
                "expected_capacity_revision":ready["capacity_revision"],"expected_price_revision":ready["price_revision"]}
        response = bundle["client"].post(bundle["path"]+"/start",json=body)
        assert response.status_code == 202
        return response.json()["run_id"],body["confirm_max_reservation_microusd"]
    parent, reviewed = admit()
    sends = []
    def transport(*_args, **_kw):
        sends.append(True)
        if len(sends) == 1:
            return proposal(bundle)
        assert bundle["client"].post(bundle["path"]+"/run/pause").status_code == 200
        raise ProviderEgressError("PROVIDER_NOT_SENT",outcome_unknown=False)
    dispatch(bundle,parent,transport)
    child, reconfirmed = admit()
    with bundle["factory"]() as s:
        budget = s.get(ModelBudgetRow,bundle["wid"])
        assert s.get(ModelRunRow,child).resume_from_run_id == parent
        assert s.get(ModelRunRow,child).native_policy_sha256 is None
        assert len(sends) == 2 and budget.spent_microusd > 0
        assert budget.reserved_microusd == reconfirmed == reviewed
        for key,value in (("parent_ceiling_microusd",reviewed),("settled_parent_microusd",budget.spent_microusd),
                          ("reserved_child_microusd",budget.reserved_microusd)):
            record_property(key,value)
