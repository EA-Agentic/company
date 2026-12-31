"""Reject inconsistent synthetic lineage at the API and worker boundaries."""
import os
from uuid import uuid4

import pytest

from agentic_company.model_runs import ModelRunError
from agentic_company.chat_model_worker import ChatModelWorker
from agentic_company.conversation_context import ConversationAuthoritySettings, ConversationContextError
from agentic_company.db import ConversationRow, ConversationTurnRow, ModelRunCallRow, ModelRunRow
from test_m2_checkpoint_acceptance import paused, require_unavailable, snapshot, temporary_fields
from test_model_connections import master_key  # noqa: F401
from test_project_execution import thread
from test_run_capabilities import admission, answer, bundle, dispatch, queue  # noqa: F401


@pytest.mark.parametrize("fault", ["turn-key","foreign-conversation","foreign-owner","foreign-agent","second-child"])
def test_worker_denies_changed_lineage_before_transport(bundle,fault):
    parent = paused(bundle)
    child = queue(bundle,bundle["grants"])
    cid = bundle["path"].split("/")[-3]
    root = f"/api/workspaces/{bundle['wid']}"
    turn = bundle["turn"]
    if fault == "turn-key":
        changes = [(ConversationTurnRow,turn,{"request_key":str(uuid4())})]
    elif fault == "foreign-owner":
        changes = [(ConversationRow,cid,{"owner_principal_id":"other-fixture-owner"})]
    elif fault == "foreign-agent":
        other = bundle["client"].post(root+"/organization/agents",json={"name":"Alternate profile","role":"Research"})
        assert other.status_code == 201
        changes = [(ConversationRow,cid,{"agent_id":other.json()["id"]})]
    else:
        path, tid, _ = thread(bundle["client"],root,bundle["agent"])
        if fault == "second-child":
            other = dict(bundle,path=path+"/turns/"+tid,turn=tid,readiness=path+"/readiness")
            sibling = queue(other,other["grants"])
            changes = [(ModelRunRow,sibling,{"resume_from_run_id":parent,"resume_checkpoint_sha256":"0"*64})]
        else:
            with bundle["factory"]() as s:
                key = s.get(ModelRunRow,child).request_key
            changes = [(ConversationTurnRow,turn,{"run_id":None}),(ConversationTurnRow,tid,{"run_id":child,"request_key":key})]
    with temporary_fields(bundle,changes):
        before = snapshot(bundle)
        require_unavailable(bundle,child)
        sends = []
        def transport(*_args,**_kwargs):
            sends.append(True)
            return answer(bundle["model"])
        try:
            dispatch(bundle,child,transport)
        except (ModelRunError, ConversationContextError):
            # These are explicit claim denials. Verify the persisted effects independently.
            pass
        after = snapshot(bundle)
        assert not sends and before[:4] == after[:4]
        assert after[4] <= before[4] and after[5] == before[5]


@pytest.mark.parametrize("fault", ["parent-call","missing-receipt","unknown-call"])
def test_admission_denial_has_no_child_or_second_reservation(bundle,fault):
    parent = paused(bundle)
    body = admission(bundle,bundle["grants"])
    seq, fields = {"parent-call":(1,{"context_manifest_sha256":"0"*64}),
                   "missing-receipt":(1,{"tool_invocation_id":None}),
                   "unknown-call":(2,{"state":"started","finished_at":None})}[fault]
    before = snapshot(bundle)
    with temporary_fields(bundle,[(ModelRunCallRow,(parent,seq),fields)]):
        response = bundle["client"].post(bundle["path"]+"/start",json=body)
        assert response.status_code == 409
        assert before == snapshot(bundle)


def test_worker_cancels_invalid_checkpoint_without_transport(bundle,monkeypatch):
    parent = paused(bundle)
    child = queue(bundle,bundle["grants"])
    sent = []
    def transport(*_args,**_kwargs):
        sent.append(True)
        return answer(bundle["model"])
    with bundle["factory"]() as s:
        active = {r.id for r in s.query(ModelRunRow).filter_by(state="queued")}
        assert active == {child}, "This recovery assertion requires a fresh disposable queue"
        url = s.bind.url.render_as_string(hide_password=False)
    if os.getenv("AGENTIC_COMPANY_TEST_DB_MODEL_URL"):
        monkeypatch.setenv("AGENTIC_COMPANY_EXPECTED_DB_ROLE","agentic_company_model_worker")
    before = snapshot(bundle)
    with temporary_fields(bundle,[(ModelRunRow,child,{"resume_checkpoint_sha256":"0"*64})]):
        worker = ChatModelWorker(url,ConversationAuthoritySettings("local"),send=transport)
        try:
            assert worker.run_once() and not worker.run_once()
        finally:
            worker.engine.dispose()
    after = snapshot(bundle)
    assert not sent and after[:4] == before[:4] and after[4] == 0 and after[5] == before[5]
    with bundle["factory"]() as s:
        assert s.get(ModelRunRow,child).state == "cancelled"
        assert s.get(ModelRunRow,parent).state == "paused"
