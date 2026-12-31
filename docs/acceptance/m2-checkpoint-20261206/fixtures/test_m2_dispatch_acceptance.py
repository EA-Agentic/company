"""Controlled interleavings at admission, claim, provider return and receipt commit."""
from threading import Event
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import event

from agentic_company import chat_dispatch
from agentic_company.db import ConversationTurnRow, ModelBudgetRow, ModelRunCallRow, ModelRunRow
from agentic_company.model_runs import mark_model_outcome_unknown
from agentic_company.provider_egress import ProviderEgressError
from agentic_company.tool_models import ToolInvocationRow
from test_model_connections import master_key  # noqa: F401
from test_run_capabilities import admission, answer, bundle, dispatch, proposal, queue  # noqa: F401


def test_stale_review_denied_after_concurrent_grant_change(bundle):
    quoted, revoked = Event(), Event()
    def admit():
        body = admission(bundle,bundle["grants"])
        quoted.set()
        assert revoked.wait(30)
        return bundle["client"].post(bundle["path"]+"/start",json=body)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(admit)
        assert quoted.wait(30)
        result = bundle["client"].post(bundle["grant_path"]+"/"+bundle["grants"][0]+"/revoke",
                                       json={"expected_version":1})
        revoked.set()
        assert result.status_code == 200 and future.result().status_code == 409
    with bundle["factory"]() as s:
        assert s.query(ModelRunRow).filter_by(workspace_id=bundle["wid"]).count() == 0
        assert s.get(ModelBudgetRow,bundle["wid"]).reserved_microusd == 0


@pytest.mark.parametrize("when", ["before-claim", "after-claim", "receipt-commit"])
def test_stop_prevents_next_effect(bundle,monkeypatch,when):
    run = queue(bundle,bundle["grants"])
    def stop():
        response = bundle["client"].post(bundle["path"]+"/run/cancel")
        assert response.status_code == 200
    if when == "before-claim":
        stop()
    else:
        hook = "claim_linked_chat_dispatch" if when == "after-claim" else "record_model_tool_invocation"
        original = getattr(chat_dispatch,hook)
        def stop_after_commit(s,*args,**kw):
            result = original(s,*args,**kw)
            event.listen(s,"after_commit",lambda _: stop(),once=True)
            return result
        monkeypatch.setattr(chat_dispatch,hook,stop_after_commit)
    sends = []
    def transport(*_args,**_kwargs):
        sends.append(True)
        return proposal(bundle)
    dispatch(bundle,run,transport)
    expected = int(when == "receipt-commit")
    assert len(sends) == expected
    with bundle["factory"]() as s:
        assert s.get(ModelRunRow,run).state == "cancelled"
        assert s.query(ModelRunCallRow).filter_by(run_id=run).count() == expected
        assert s.query(ToolInvocationRow).filter_by(run_id=run).count() == expected
        assert s.get(ModelBudgetRow,bundle["wid"]).reserved_microusd == 0


@pytest.mark.parametrize("outcome", ["answer", "unknown", "stale-worker"])
def test_inflight_final_or_unknown_is_never_replayed(bundle,outcome):
    run = queue(bundle,bundle["grants"])
    sends = []
    def transport(*_args,**_kwargs):
        sends.append(True)
        if outcome == "stale-worker":
            with bundle["factory"].begin() as s:
                assert mark_model_outcome_unknown(s,bundle["wid"],run)
        else:
            assert bundle["client"].post(bundle["path"]+"/run/pause").status_code == 200
        if outcome == "unknown":
            raise ProviderEgressError("PROVIDER_TIMEOUT",outcome_unknown=True)
        return answer(bundle["model"])
    dispatch(bundle,run,transport)
    assert dispatch(bundle,run,transport).state == "not_claimed"
    assert len(sends) == 1
    with bundle["factory"]() as s:
        row = s.get(ModelRunRow,run)
        turn = s.get(ConversationTurnRow,bundle["turn"])
        budget = s.get(ModelBudgetRow,bundle["wid"])
        if outcome == "answer":
            assert row.state == "completed" and turn.response_text == "A recorded answer"
            assert budget.spent_microusd > 0 and budget.reserved_microusd == 0
        else:
            assert row.state == "unknown" and turn.response_text is None
            assert budget.reserved_microusd > 0
