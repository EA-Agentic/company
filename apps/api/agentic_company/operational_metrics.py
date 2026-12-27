"""Identifier-free operational counts; no external metrics dependency."""
from sqlalchemy import and_, func, or_, select

from agentic_company.db import ModelBudgetReservationRow, ModelBudgetRow, ModelRunRow
from agentic_company.project_scope_models import ProjectBudgetRow, ProjectConversationRow, ProjectRunRow


def _counter_drift(session, budget, totals, scope_columns):
    """Count mismatched scopes and reservations with no matching budget row."""
    join = and_(*(getattr(budget, key) == getattr(totals.c, key) for key in scope_columns))
    dollars = func.coalesce(totals.c.dollars, 0)
    credits = func.coalesce(totals.c.credits, 0)
    # Subtraction avoids overflowing a signed bigint when both counters
    # are large. A zero credit balance is valid without a credit ceiling.
    invalid_balance = or_(
        budget.limit_microusd < 0, budget.spent_microusd < 0, budget.reserved_microusd < 0,
        budget.spent_microusd > budget.limit_microusd - budget.reserved_microusd,
        budget.spent_microcredits < 0, budget.reserved_microcredits < 0,
        and_(budget.limit_microcredits.is_(None),
             or_(budget.spent_microcredits > 0, budget.reserved_microcredits > 0)),
        budget.spent_microcredits > budget.limit_microcredits - budget.reserved_microcredits)
    mismatched = session.scalar(select(func.count()).select_from(budget)
        .outerjoin(totals, join).where(or_(invalid_balance, budget.reserved_microusd != dollars,
                                          budget.reserved_microcredits != credits,
                                          and_(credits > 0, budget.limit_microcredits.is_(None)))))
    missing = session.scalar(select(func.count()).select_from(totals)
        .outerjoin(budget, join).where(budget.workspace_id.is_(None)))
    return int(mismatched or 0) + int(missing or 0)


def reservation_health(session) -> dict:
    run = ModelRunRow
    reservation = ModelBudgetReservationRow
    scope = and_(reservation.workspace_id == run.workspace_id, reservation.run_id == run.id)
    # Detect malformed units even when the ledger and admission agree.
    invalid_amount = or_(
        and_(reservation.reserved_microcredits.is_(None), reservation.reserved_microusd <= 0),
        and_(reservation.reserved_microcredits.is_not(None), or_(
            reservation.reserved_microcredits <= 0, reservation.reserved_microusd != 0)))
    active = run.state.in_(("queued", "dispatching", "unknown"))
    # Missing, finalized or mismatched reservations are different from unknown
    # provider results that still own a valid outstanding reservation.
    missing = session.scalar(select(func.count()).select_from(run)
        .outerjoin(reservation, scope).where(active, reservation.id.is_(None)))
    invalid = session.scalar(select(func.count()).select_from(run)
        .join(reservation, scope).where(active, or_(
            reservation.state != "reserved", invalid_amount,
            reservation.reserved_microusd.is_distinct_from(run.budget_microusd),
            reservation.reserved_microcredits.is_distinct_from(run.budget_microcredits),
            reservation.actual_microusd.is_not(None),
            reservation.actual_microcredits.is_not(None))))
    reserved = session.scalar(select(func.count()).select_from(reservation)
        .where(reservation.state == "reserved"))
    terminal_reserved = session.scalar(select(func.count()).select_from(run)
        .join(reservation, scope).where(run.state.in_(("completed", "cancelled", "paused")),
                                      reservation.state == "reserved"))
    # A settled row has exactly one charge in the unit of the original reservation.
    # Unknown outcomes remain outstanding and never enter this check.
    settled_invalid = session.scalar(select(func.count()).select_from(reservation)
        .join(run, scope).where(reservation.state == "settled", or_(invalid_amount,
            reservation.reserved_microusd.is_distinct_from(run.budget_microusd),
            reservation.reserved_microcredits.is_distinct_from(run.budget_microcredits),
            and_(reservation.reserved_microcredits.is_(None), or_(
                reservation.actual_microcredits.is_not(None), reservation.actual_microusd.is_(None),
                reservation.actual_microusd < 0, reservation.actual_microusd > reservation.reserved_microusd)),
            and_(reservation.reserved_microcredits.is_not(None), or_(
                reservation.actual_microusd.is_not(None), reservation.actual_microcredits.is_(None),
                reservation.actual_microcredits < 0, reservation.actual_microcredits > reservation.reserved_microcredits)))))
    amounts = (func.sum(reservation.reserved_microusd).label("dollars"),
               func.sum(reservation.reserved_microcredits).label("credits"))
    workspace_totals = select(reservation.workspace_id, *amounts).where(
        reservation.state == "reserved").group_by(reservation.workspace_id).subquery()
    project_id = func.coalesce(ProjectRunRow.advisory_project_id, ProjectConversationRow.project_id)
    project_totals = (select(reservation.workspace_id, project_id.label("project_id"), *amounts)
        .join(ProjectRunRow, and_(ProjectRunRow.workspace_id == reservation.workspace_id,
                                  ProjectRunRow.run_id == reservation.run_id))
        .outerjoin(ProjectConversationRow, and_(ProjectConversationRow.workspace_id == ProjectRunRow.workspace_id,
                                               ProjectConversationRow.conversation_id == ProjectRunRow.conversation_id))
        .where(reservation.state == "reserved").group_by(reservation.workspace_id, project_id).subquery())
    return {"invalid_settlement": int(settled_invalid or 0), "outstanding": int(reserved or 0), "active_missing_reservation": int(missing or 0),
            "active_invalid_reservation": int(invalid or 0), "terminal_with_reservation": int(terminal_reserved or 0),
            "workspace_counter_drift": _counter_drift(session, ModelBudgetRow, workspace_totals, ("workspace_id",)),
            "project_counter_drift": _counter_drift(session, ProjectBudgetRow, project_totals,
                                                   ("workspace_id", "project_id"))}
