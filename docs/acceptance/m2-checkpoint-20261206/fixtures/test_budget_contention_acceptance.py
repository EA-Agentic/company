"""Persisted outcomes for two independent Runs contending for the last authorized read."""
from collections import Counter
from threading import Barrier, Lock

import pytest

from agentic_company.db import ConversationTurnRow, ModelBudgetRow, ModelBudgetReservationRow, ModelRunCallRow, ModelRunRow
from agentic_company.project_scope_models import ProjectBudgetRow
from agentic_company.tool_models import ToolGrantRow, ToolInvocationRow
from test_model_connections import master_key  # noqa: F401
from test_project_execution import enroll, thread
from test_run_capabilities import answer, bundle, dispatch, parallel, proposal, queue  # noqa: F401


@pytest.mark.parametrize("iteration", range(2))
@pytest.mark.parametrize("project_scoped", [False, True], ids=["workspace","project"])
@pytest.mark.parametrize("unit", ["microusd","microcredits"])
def test_one_remaining_read_settles_both_runs_exactly(bundle,unit,project_scoped,iteration):
    client, wid = bundle["client"], bundle["wid"]
    root = f"/api/workspaces/{wid}"
    rate = 1000
    if unit == "microcredits":
        rate = 1_000_000
        providers = root+"/model-connections"
        provider = client.get(providers).json()[0]["id"]
        priced = client.put(f"{providers}/{provider}/models/{bundle['model_record']}/pricing",json={
            "expected_revision":1,"expected_connection_version":1,"expected_model_version":1,
            "input_microcredits_per_million":rate,"output_microcredits_per_million":rate})
        assert priced.status_code == 200
        assert client.put(providers+"/budget-policy/current",json={"expected_version":1,"limit_microcredits":400000}).status_code == 200
    project = None
    if project_scoped:
        project, execution = enroll(client,root,"Scoped budget",limit=400000)
        if unit == "microcredits":
            assert client.put(execution+"/budget",json={"expected_version":1,"limit_microcredits":400000}).status_code == 200
    search = bundle["issue"]("knowledge.search",calls=1,project=project)
    excerpt = bundle["issue"]("knowledge.artifact_excerpt",calls=2,project=project)
    runs = {}
    for _ in range(2):
        path, tid, _cid = thread(client,root,bundle["agent"],project)
        fixture = dict(bundle,turn=tid,path=path+"/turns/"+tid,readiness=path+"/readiness")
        runs[queue(fixture,(search,excerpt))] = fixture
    def budgets(s):
        rows = [s.get(ModelBudgetRow,wid)]
        if project_scoped:
            rows.append(s.query(ProjectBudgetRow).filter_by(workspace_id=wid,project_id=project).one())
        return [(r.version,getattr(r,"reserved_"+unit),getattr(r,"spent_"+unit)) for r in rows]
    with bundle["factory"]() as s:
        before = budgets(s)
    barrier, lock, sends = Barrier(2), Lock(), Counter()
    def work(run):
        def transport(_url,_key,payload,**_kwargs):
            with lock:
                sends[run] += 1
            if not any(item["role"] == "tool" for item in payload["messages"]):
                barrier.wait(timeout=45)
                return proposal(runs[run])
            return answer(bundle["model"])
        return dispatch(runs[run],run,transport)
    first,second = runs
    parallel(lambda:work(first),lambda:work(second))
    with bundle["factory"]() as s:
        assert s.get(ToolGrantRow,search).used_calls == 1
        assert s.query(ToolInvocationRow).filter_by(grant_id=search).count() == 1
        charges = []
        visible = 0
        for run,fixture in runs.items():
            row,turn = s.get(ModelRunRow,run),s.get(ConversationTurnRow,fixture["turn"])
            assert row.state == "completed" and turn.state == "completed" and turn.run_id == run
            visible += int(turn.response_text is not None)
            calls = s.query(ModelRunCallRow).filter_by(run_id=run).all()
            assert len(calls) == sends[run] and all(c.state=="recorded" for c in calls)
            charge = sum((tokens*rate+999999)//1000000 for c in calls for tokens in (c.input_tokens,c.output_tokens))
            reservation = s.query(ModelBudgetReservationRow).filter_by(run_id=run,workspace_id=wid).one()
            assert reservation.state=="settled" and getattr(reservation,"actual_"+unit)==charge
            assert charge <= getattr(reservation,"reserved_"+unit)
            charges.append(charge)
        assert visible == 1 and sorted(sends.values()) == [1,2]
        after = budgets(s)
        assert after == [(v+2,0,spent+sum(charges)) for v,reserved,spent in before]
    for run in runs:
        assert work(run).state == "not_claimed"
    assert sorted(sends.values()) == [1,2]
    with bundle["factory"]() as s:
        assert budgets(s) == after



def test_concurrent_exact_settlement_and_rolled_back_failure(bundle):
    from agentic_company.model_budgets import ModelBudgetError, settle_model_budget
    run = queue(bundle,bundle["grants"])
    wid = bundle["wid"]
    def state():
        with bundle["factory"]() as s:
            b = s.get(ModelBudgetRow,wid)
            r = s.query(ModelBudgetReservationRow).filter_by(workspace_id=wid,run_id=run).one()
            return b.version,b.reserved_microusd,b.spent_microusd,r.state,r.actual_microusd
    before = state()
    with pytest.raises(RuntimeError,match="fixture rollback"):
        with bundle["factory"].begin() as s:
            settle_model_budget(s,wid,run,1)
            raise RuntimeError("fixture rollback")
    assert state() == before
    barrier = Barrier(2)
    def settle():
        with bundle["factory"].begin() as s:
            barrier.wait(timeout=45)
            return settle_model_budget(s,wid,run,1).id
    first,second = parallel(settle,settle)
    assert first == second and state() == (before[0]+1,0,before[2]+1,"settled",1)
    with bundle["factory"].begin() as s, pytest.raises(ModelBudgetError,match="SETTLEMENT_CONFLICT"):
        settle_model_budget(s,wid,run,2)
    assert state() == (before[0]+1,0,before[2]+1,"settled",1)


def test_sqlite_busy_writer_rolls_back_without_counter_change(bundle):
    from sqlalchemy import text
    from sqlalchemy.exc import OperationalError
    from agentic_company.model_budgets import lock_workspace_budget
    wid = bundle["wid"]
    with bundle["factory"].begin() as writer:
        row = lock_workspace_budget(writer,wid)
        before = row.version,row.reserved_microusd,row.spent_microusd
        assert writer.bind.dialect.name == "sqlite"
        with pytest.raises(OperationalError,match="locked"):
            with bundle["factory"].begin() as contender:
                contender.execute(text("PRAGMA busy_timeout=1"))
                lock_workspace_budget(contender,wid)
    with bundle["factory"].begin() as retry:
        row = lock_workspace_budget(retry,wid)
        assert before == (row.version,row.reserved_microusd,row.spent_microusd)
