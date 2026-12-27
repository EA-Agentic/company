"""Operator metrics distinguish unknown outcomes from corrupt reservation accounting."""
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from agentic_company.db import ModelBudgetReservationRow, ModelBudgetRow
from agentic_company.main import create_app
from agentic_company.model_runs import claim_model_dispatch, mark_model_outcome_unknown, prepare_model_run
from agentic_company.operational_metrics import reservation_health
from agentic_company.project_scope_models import ProjectBudgetRow
from test_model_connections import master_key  # noqa: F401
from test_model_runs import setup
from test_project_execution import enroll, start, thread
from test_run_references import configured


def test_outstanding_unknown_is_not_a_ledger_error(tmp_path, master_key):
    app = create_app(f"sqlite:///{tmp_path / 'ledger.db'}")
    with TestClient(app) as client:
        wid, agent, *_ = setup(client)
    factory = app.state.security.factory
    with factory.begin() as session:
        run = prepare_model_run(session, wid, str(uuid4()), agent, 40)
        run_id = run.id
    with factory.begin() as session:
        assert claim_model_dispatch(session, wid, run_id)
    with factory.begin() as session:
        mark_model_outcome_unknown(session, wid, run_id)
    with factory.begin() as session:
        from agentic_company.telemetry import run_trace
        from agentic_company.db import ModelRunRow
        trace = run_trace(session, session.get(ModelRunRow, run_id))
        assert trace["queue_wait_ms"] >= 0
        assert trace["first_dispatch_event_id"] == next(
            event["id"] for event in trace["state_events"] if event["state"] == "dispatching")
        assert trace["provider_send_proven_by_fence"] is False
        before = reservation_health(session)
        assert before == {"invalid_settlement": 0, "outstanding": 1, "active_missing_reservation": 0, "active_invalid_reservation": 0,
                          "terminal_with_reservation": 0, "workspace_counter_drift": 0, "project_counter_drift": 0}
        reservation = session.scalar(select(ModelBudgetReservationRow).where(ModelBudgetReservationRow.run_id == run_id))
        budget = session.get(ModelBudgetRow, wid)
        original = budget.spent_microusd
        budget.spent_microusd = budget.limit_microusd - budget.reserved_microusd
        session.flush()
        assert reservation_health(session)["workspace_counter_drift"] == 0
        budget.spent_microusd += 1
        session.flush()
        assert reservation_health(session)["workspace_counter_drift"] == 1
        assert reservation.state == "reserved"
        budget.spent_microusd = original
        reservation.reserved_microusd += 1
        session.flush()
        after = reservation_health(session)
        assert after["active_invalid_reservation"] == 1
        assert after["workspace_counter_drift"] == 1
        assert after["outstanding"] == 1
        assert session.get(ModelBudgetRow, wid).reserved_microusd == 40
        reservation.reserved_microusd -= 1
        run = session.get(ModelRunRow, run_id)
        for usd, credits in ((0, None), (-1, None), (40, 4), (0, 0)):
            run.budget_microusd = reservation.reserved_microusd = usd
            run.budget_microcredits = reservation.reserved_microcredits = credits
            session.flush()
            assert reservation_health(session)["active_invalid_reservation"] == 1
        run.budget_microusd = reservation.reserved_microusd = 40
        run.budget_microcredits = reservation.reserved_microcredits = None
        # A settled row is an accounting defect even if a matching reservation ID exists.
        reservation.state = "settled"
        session.flush()
        assert reservation_health(session)["active_invalid_reservation"] == 1
        assert reservation_health(session)["active_missing_reservation"] == 0


def test_project_counter_drift_is_scope_only_and_read_only(tmp_path, master_key):
    app = create_app(f"sqlite:///{tmp_path / 'project-ledger.db'}")
    with TestClient(app) as client:
        wid, agent, _ = configured(client)
        root = f"/api/workspaces/{wid}"
        project, _ = enroll(client, root, "Project budget")
        path, tid, _ = thread(client, root, agent, project)
        started, _ = start(client, path, tid)
        assert started.status_code == 202, started.text
    with app.state.security.factory.begin() as session:
        before = reservation_health(session)
        assert before["project_counter_drift"] == 0
        assert before["workspace_counter_drift"] == 0
        budget = session.get(ProjectBudgetRow, (wid, project))
        balance = budget.reserved_microusd
        assert balance > 0
        budget.reserved_microusd += 1
        session.flush()
        after = reservation_health(session)
        assert after["project_counter_drift"] == 1
        assert after["workspace_counter_drift"] == 0
        assert after["active_invalid_reservation"] == 0
        assert budget.reserved_microusd == balance + 1
        assert str(wid) not in str(after) and str(project) not in str(after)
