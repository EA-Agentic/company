"""Versioned native candidate evaluation and explicit independent review."""
from __future__ import annotations

import json
import os
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from agentic_company.agent_revision_codec import canonical_json
from agentic_company.config_repository import Identifier, Digest, Initialize, digest, get_commit, read_tree, request_digest, write_actor
from agentic_company.db import WorkspaceRow
from agentic_company.m7_evaluation_models import (
    EvaluationSuiteRow, EvaluationSuiteReviewRow, EvaluationSuiteStopRow,
    EvaluationRunRow, EvaluationRunReviewRow,
)
from agentic_company.m7_evaluation_engine import (
    ENGINES, SuiteDefinition, canonical_definition, deterministic_comparison, run_comparison,
)
from agentic_company.security_models import WorkspaceMemberRow
from agentic_company.workspace_invitations import principal_for

BASE = "/api/workspaces/{wid}/evaluation"
MAX_SUITES = 128
MAX_RUNS = 256


class SuiteCreate(Initialize):
    name: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    expected_latest_version: int = Field(strict=True, ge=0)
    definition: SuiteDefinition


class SuiteReview(Initialize):
    definition_sha256: Digest
    decision: Literal["accepted", "changes_required"]
    note: str = Field(min_length=10, max_length=1000)


class SuiteStop(Initialize):
    definition_sha256: Digest
    reason: str = Field(min_length=10, max_length=1000)
    confirm: Literal[True]


class RunCreate(Initialize):
    suite_id: Identifier
    definition_sha256: Digest
    change_id: Identifier
    expected_version: int = Field(strict=True, ge=1)
    expected_preview_sha256: Digest
    expected_candidate_tree_sha256: Digest
    confirm_isolated_preview: Literal[True]


class RunRecheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    receipt_sha256: Digest
    expected_version: int = Field(strict=True, ge=1)
    expected_preview_sha256: Digest
    expected_candidate_tree_sha256: Digest
    confirm_isolated_preview: Literal[True]


class RunReview(Initialize):
    receipt_sha256: Digest
    decision: Literal["accepted", "changes_required"]
    note: str = Field(min_length=10, max_length=1000)


def _workspace(session, wid):
    row = session.get(WorkspaceRow, wid, populate_existing=True)
    if row is None or row.archived_at is not None:
        raise HTTPException(404, "Workspace unavailable")


def _suite(session, wid, sid):
    row = session.get(EvaluationSuiteRow, sid, populate_existing=True)
    if row is None or row.workspace_id != wid:
        raise HTTPException(404, "Evaluation suite unavailable")
    try:
        value = json.loads(row.definition_json)
        definition = SuiteDefinition.model_validate(value["definition"])
        if (value != canonical_definition(definition, value["engine"])
                or canonical_json(value).decode() != row.definition_json
                or digest(value) != row.definition_sha256):
            raise ValueError()
    except (ValueError, KeyError, TypeError, UnicodeError):
        raise HTTPException(409, "Evaluation suite identity unavailable") from None
    return row, definition


def _suite_engine(row):
    # The caller has already checked the complete canonical suite identity.
    return json.loads(row.definition_json)["engine"]


def _live_reviewer(session, security, decision):
    if not security.enabled:
        return decision.reviewer == "local-operator" and decision.authority == "local_confirmation"
    if decision.authority != "human_reviewer":
        return False
    member = session.get(WorkspaceMemberRow, (decision.workspace_id, decision.reviewer), populate_existing=True)
    platform_admin = any(principal_for(security.settings.issuer, subject) == decision.reviewer
                         for subject in security.settings.admin_subjects)
    return bool(platform_admin or member and member.role in ("reviewer", "admin"))


def _review_view(row):
    if not row:
        return None
    return {"decision": row.decision, "authority": row.authority, "note": row.note,
            "created_at": row.created_at}


def _approved_suite(session, security, row):
    review = session.get(EvaluationSuiteReviewRow, row.id, populate_existing=True)
    stop = session.get(EvaluationSuiteStopRow, row.id, populate_existing=True)
    if (stop is not None or not review or review.workspace_id != row.workspace_id
            or review.definition_sha256 != row.definition_sha256 or review.decision != "accepted"
            or not _live_reviewer(session, security, review)
            or security.enabled and review.reviewer == row.author):
        raise HTTPException(409, "Current independently reviewed, unstopped evaluation suite required")
    return review


def _suite_view(session, security, row):
    _, definition = _suite(session, row.workspace_id, row.id)
    decision = session.get(EvaluationSuiteReviewRow, row.id)
    stop = session.get(EvaluationSuiteStopRow, row.id)
    try:
        _approved_suite(session, security, row)
        available = True
    except HTTPException:
        available = False
    return {"id": row.id, "name": row.name, "version": row.version, "definition_sha256": row.definition_sha256,
            "definition": definition.model_dump(mode="json"), "engine": _suite_engine(row),
            "review": _review_view(decision),
            "stopped": stop is not None, "available_for_preview": available, "created_at": row.created_at}


def _run(session, wid, rid):
    row = session.get(EvaluationRunRow, rid, populate_existing=True)
    if row is None or row.workspace_id != wid:
        raise HTTPException(404, "Evaluation run unavailable")
    return row


def _receipt(row):
    try:
        value = json.loads(row.receipt_json)
        if (canonical_json(value).decode() != row.receipt_json or digest(value) != row.receipt_sha256
                or value["workspace_id"] != row.workspace_id or value["run_id"] != row.id
                or value["change_id"] != row.change_id or value["suite_id"] != row.suite_id
                or type(value["schema_version"]) is not int or value["schema_version"] != 1
                or value["engine"] not in ENGINES or value["runtime_activated"] is not False):
            raise ValueError()
        return value
    except (ValueError, KeyError, TypeError, UnicodeError):
        raise HTTPException(409, "Evaluation receipt integrity failed") from None


def _bound_run(session, wid, cid):
    return session.scalar(select(EvaluationRunRow).where(EvaluationRunRow.workspace_id == wid,
                                                         EvaluationRunRow.change_id == cid))


def _required():
    value = os.getenv("AGENTIC_COMPANY_REQUIRE_EVALUATED_CHANGES", "false")
    if value not in ("true", "false"):
        raise HTTPException(503, "Evaluation policy configuration unavailable")
    return value == "true"


def _verified_comparison(session, security, change, row):
    """Reconstruct exact source, suite and result before accepting a receipt.

    A digest alone establishes byte identity, not that required observations
    really pass. The local deterministic engine is bounded and side-effect-free,
    so compare its current result to the original except for measured timing.
    This also keeps external checks not_run even if stored JSON is malformed.
    """
    from agentic_company.config_changes import _candidate
    from agentic_company.m7_improvement_changes import requires_improvement_evaluation

    # Private improvement inputs can disappear independently of the immutable
    # published revision. Recheck their current provenance without exposing it.
    requires_improvement_evaluation(session, change)
    receipt = _receipt(row)
    suite, definition = _suite(session, change.workspace_id, row.suite_id)
    _approved_suite(session, security, suite)
    try:
        candidate = _candidate(session, change)
        before = read_tree(session, change.workspace_id, change.target_head)
        engine = _suite_engine(suite)
        if (row.change_id != change.id or receipt["engine"] != engine
                or receipt["definition_sha256"] != suite.definition_sha256
                or receipt["candidate_tree_sha256"] != change.candidate_tree_sha256
                or receipt["preview_sha256"] != change.preview_sha256
                or receipt["baseline_tree_sha256"] != digest(before)
                or digest(candidate) != change.candidate_tree_sha256):
            raise ValueError()
        fresh = run_comparison(session, change.workspace_id, before, candidate,
                               definition, suite.definition_sha256, engine)
        matches = deterministic_comparison(fresh) == deterministic_comparison(receipt["comparison"])
        return receipt, matches, fresh
    except (ValueError, KeyError, TypeError, RecursionError, UnicodeError, OverflowError):
        raise HTTPException(409, "Current exact evaluation case matrix unavailable") from None


def require_evaluation_ready(session, security, change, *, force_required=False):
    """Native protected merge/release fence. No evaluator can authorize activation."""
    from agentic_company.m7_improvement_changes import requires_improvement_evaluation
    row = _bound_run(session, change.workspace_id, change.id)
    if row is None:
        improvement_required = requires_improvement_evaluation(session, change)
        if force_required or improvement_required or _required():
            raise HTTPException(409, "An exact reviewed evaluation is required")
        return
    review = session.get(EvaluationRunReviewRow, row.id, populate_existing=True)
    if (not review or review.workspace_id != change.workspace_id
            or review.receipt_sha256 != row.receipt_sha256 or review.decision != "accepted"
            or not _live_reviewer(session, security, review)
            or security.enabled and review.reviewer in (row.actor, change.created_by,
                         get_commit(session, change.workspace_id, change.source_head).author)):
        raise HTTPException(409, "Exact evaluation or independent review is not current and passing")
    _, matches, fresh = _verified_comparison(session, security, change, row)
    if not matches or fresh["gate_passed"] is not True:
        raise HTTPException(409, "Required, failed or regressed checks block acceptance")


def _run_view(session, security, row):
    from agentic_company.config_changes import get_change, _stale
    value = _receipt(row)
    change = get_change(session, row.workspace_id, row.change_id)
    review = session.get(EvaluationRunReviewRow, row.id)
    ready = False
    if not _stale(session, change):
        try:
            require_evaluation_ready(session, security, change, force_required=True)
            ready = True
        except HTTPException:
            pass
    return {"id": row.id, "change_id": row.change_id, "suite_id": row.suite_id,
            "receipt_sha256": row.receipt_sha256, "receipt": value, "review": _review_view(review),
            "current_evaluation_ready": ready, "created_at": row.created_at,
            "runtime_activated": False}


def _note(value):
    clean = value.strip()
    if not 10 <= len(clean) <= 1000 or "\x00" in clean:
        raise HTTPException(422, "A bounded meaningful decision is required")
    try:
        clean.encode("utf-8")
    except UnicodeError:
        raise HTTPException(422, "Invalid decision text") from None
    return clean


def _decision_replay(row, actor, wid, target_sha, payload, field):
    if (row.workspace_id != wid or row.reviewer != actor or row.request_id != payload.request_id
            or getattr(row, field) != target_sha or row.decision != payload.decision or row.note != _note(payload.note)):
        raise HTTPException(409, "Evaluation decision already recorded")
    return _review_view(row)


def register_native_evaluation_routes(app, factory):
    @app.get(BASE + "/suites")
    def suites(wid: Identifier, request: Request, response: Response, after: Identifier | None = None):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _workspace(session, wid)
            query = select(EvaluationSuiteRow).where(EvaluationSuiteRow.workspace_id == wid)
            if after:
                query = query.where(EvaluationSuiteRow.id > after)
            rows = session.scalars(query.order_by(EvaluationSuiteRow.id).limit(51)).all()
            return {"items": [_suite_view(session, request.app.state.security, row) for row in rows[:50]],
                    "next_cursor": rows[49].id if len(rows) > 50 else None,
                    "evaluated_changes_required": _required()}

    @app.post(BASE + "/suites", status_code=201)
    def create_suite(wid: Identifier, payload: SuiteCreate, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "admin")
            definition = canonical_definition(payload.definition)
            raw = canonical_json(definition).decode()
            sha = digest(definition)
            prior = session.scalar(select(EvaluationSuiteRow).where(
                EvaluationSuiteRow.workspace_id == wid, EvaluationSuiteRow.request_id == payload.request_id))
            if prior:
                if (prior.author != actor or prior.name != payload.name or prior.definition_sha256 != sha
                        or prior.version != payload.expected_latest_version + 1):
                    raise HTTPException(409, "Suite request identity changed")
                return _suite_view(session, request.app.state.security, prior)
            count = session.scalar(select(func.count()).select_from(EvaluationSuiteRow).where(EvaluationSuiteRow.workspace_id == wid))
            latest = session.scalar(select(func.max(EvaluationSuiteRow.version)).where(
                EvaluationSuiteRow.workspace_id == wid, EvaluationSuiteRow.name == payload.name)) or 0
            if count >= MAX_SUITES or latest != payload.expected_latest_version:
                raise HTTPException(409, "Suite version changed or capacity reached")
            row = EvaluationSuiteRow(id=str(uuid4()), workspace_id=wid, name=payload.name, version=latest + 1,
                author=actor, request_id=payload.request_id, definition_json=raw, definition_sha256=sha)
            session.add(row)
            session.flush()
            return _suite_view(session, request.app.state.security, row)

    @app.post(BASE + "/suites/{sid}/review")
    def review_suite(wid: Identifier, sid: Identifier, payload: SuiteReview, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "review")
            row, _ = _suite(session, wid, sid)
            security = request.app.state.security
            if row.definition_sha256 != payload.definition_sha256:
                raise HTTPException(409, "Review the exact suite definition")
            prior = session.get(EvaluationSuiteReviewRow, sid)
            if prior:
                return _decision_replay(prior, actor, wid, row.definition_sha256, payload, "definition_sha256")
            if security.enabled and actor == row.author:
                raise HTTPException(403, "Independent reviewer required")
            if session.get(EvaluationSuiteStopRow, sid):
                raise HTTPException(409, "Suite is stopped")
            conflict = session.scalar(select(EvaluationSuiteReviewRow.suite_id).where(
                EvaluationSuiteReviewRow.workspace_id == wid, EvaluationSuiteReviewRow.request_id == payload.request_id))
            if conflict:
                raise HTTPException(409, "Decision request identity changed")
            row = EvaluationSuiteReviewRow(suite_id=sid, workspace_id=wid, reviewer=actor,
                authority="human_reviewer" if security.enabled else "local_confirmation",
                decision=payload.decision, definition_sha256=payload.definition_sha256,
                request_id=payload.request_id, note=_note(payload.note))
            session.add(row)
            session.flush()
            return _review_view(row)

    @app.post(BASE + "/suites/{sid}/stop")
    def stop_suite(wid: Identifier, sid: Identifier, payload: SuiteStop, request: Request):
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "review")
            row, _ = _suite(session, wid, sid)
            if row.definition_sha256 != payload.definition_sha256:
                raise HTTPException(409, "Inspect exact suite")
            prior = session.get(EvaluationSuiteStopRow, sid)
            if prior is None:
                session.add(EvaluationSuiteStopRow(suite_id=sid, workspace_id=wid, actor=actor,
                    definition_sha256=row.definition_sha256, reason=_note(payload.reason)))
            elif prior.definition_sha256 != row.definition_sha256:
                raise HTTPException(409, "Suite stop integrity failed")
            return {"suite_id": sid, "stopped": True, "runtime_activated": False}

    @app.post(BASE + "/runs", status_code=201)
    def evaluate(wid: Identifier, payload: RunCreate, request: Request):
        from agentic_company.config_changes import get_change, _current_candidate
        from agentic_company.m7_improvement_changes import requires_improvement_evaluation
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "edit")
            security = request.app.state.security
            sha = request_digest("native-evaluation", payload, workspace_id=wid)
            prior = session.scalar(select(EvaluationRunRow).where(
                EvaluationRunRow.workspace_id == wid, EvaluationRunRow.request_id == payload.request_id))
            if prior:
                if prior.actor != actor or prior.request_sha256 != sha:
                    raise HTTPException(409, "Evaluation request identity changed")
                return _run_view(session, security, prior)
            change = get_change(session, wid, payload.change_id)
            if change.state != "open" or _bound_run(session, wid, change.id):
                raise HTTPException(409, "Choose a new open candidate without an evaluation binding")
            suite, definition = _suite(session, wid, payload.suite_id)
            if suite.definition_sha256 != payload.definition_sha256:
                raise HTTPException(409, "Suite identity changed")
            _approved_suite(session, security, suite)
            count = session.scalar(select(func.count()).select_from(EvaluationRunRow).where(EvaluationRunRow.workspace_id == wid))
            if count >= MAX_RUNS:
                raise HTTPException(409, "Evaluation capacity reached")
            candidate = _current_candidate(session, change, payload)
            requires_improvement_evaluation(session, change)
            before = read_tree(session, wid, change.target_head)
            try:
                comparison = run_comparison(session, wid, before, candidate, definition, suite.definition_sha256, _suite_engine(suite))
            except (ValueError, KeyError, TypeError, UnicodeError, RecursionError):
                raise HTTPException(409, "Candidate evaluation contract failed closed") from None
            rid = str(uuid4())
            receipt = {"schema_version": 1, "engine": _suite_engine(suite), "workspace_id": wid, "run_id": rid,
                "change_id": change.id, "suite_id": suite.id, "definition_sha256": suite.definition_sha256,
                "preview_sha256": change.preview_sha256, "candidate_tree_sha256": change.candidate_tree_sha256,
                "baseline_tree_sha256": digest(before), "comparison": comparison,
                "runtime_activated": False}
            row = EvaluationRunRow(id=rid, workspace_id=wid, change_id=change.id, suite_id=suite.id,
                actor=actor, request_id=payload.request_id, request_sha256=sha,
                receipt_json=canonical_json(receipt).decode(), receipt_sha256=digest(receipt))
            session.add(row)
            session.flush()
            return _run_view(session, security, row)

    @app.get(BASE + "/changes/{cid}")
    def change_evaluation(wid: Identifier, cid: Identifier, request: Request, response: Response):
        from agentic_company.config_changes import get_change
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _workspace(session, wid)
            get_change(session, wid, cid)
            row = _bound_run(session, wid, cid)
            return {"evaluation": _run_view(session, request.app.state.security, row) if row else None,
                    "evaluated_changes_required": _required()}

    @app.get(BASE + "/runs")
    def runs(wid: Identifier, request: Request, response: Response, after: Identifier | None = None):
        response.headers["Cache-Control"] = "no-store"
        with factory() as session:
            _workspace(session, wid)
            query = select(EvaluationRunRow).where(EvaluationRunRow.workspace_id == wid)
            if after:
                query = query.where(EvaluationRunRow.id > after)
            rows = session.scalars(query.order_by(EvaluationRunRow.id).limit(21)).all()
            return {"items": [_run_view(session, request.app.state.security, row) for row in rows[:20]],
                    "next_cursor": rows[19].id if len(rows) > 20 else None}

    @app.post(BASE + "/runs/{rid}/review")
    def review_run(wid: Identifier, rid: Identifier, payload: RunReview, request: Request):
        from agentic_company.config_changes import get_change, _stale
        with factory.begin() as session:
            actor = write_actor(session, request, wid, "review")
            row = _run(session, wid, rid)
            _receipt(row)
            change = get_change(session, wid, row.change_id)
            security = request.app.state.security
            if payload.receipt_sha256 != row.receipt_sha256 or _stale(session, change):
                raise HTTPException(409, "Review the exact current candidate evaluation")
            prior = session.get(EvaluationRunReviewRow, rid)
            if prior:
                return _decision_replay(prior, actor, wid, row.receipt_sha256, payload, "receipt_sha256")
            suite, _ = _suite(session, wid, row.suite_id)
            _approved_suite(session, security, suite)
            if security.enabled and actor in (row.actor, change.created_by, get_commit(session, wid, change.source_head).author):
                raise HTTPException(403, "Independent reviewer required")
            if payload.decision == "accepted":
                _, matches, fresh = _verified_comparison(session, security, change, row)
                if not matches or fresh["gate_passed"] is not True:
                    raise HTTPException(409, "Required, failed or regressed checks block acceptance")
            conflict = session.scalar(select(EvaluationRunReviewRow.run_id).where(
                EvaluationRunReviewRow.workspace_id == wid, EvaluationRunReviewRow.request_id == payload.request_id))
            if conflict:
                raise HTTPException(409, "Decision request identity changed")
            review = EvaluationRunReviewRow(run_id=rid, workspace_id=wid, reviewer=actor,
                authority="human_reviewer" if security.enabled else "local_confirmation", decision=payload.decision,
                receipt_sha256=row.receipt_sha256, request_id=payload.request_id, note=_note(payload.note))
            session.add(review)
            session.flush()
            return _review_view(review)


    @app.post(BASE + "/runs/{rid}/recheck")
    def recheck_run(wid: Identifier, rid: Identifier, payload: RunRecheck, request: Request,
                    response: Response):
        """Compare a recorded candidate again without writing or promoting it."""
        from agentic_company.config_changes import get_change, _current_candidate
        from agentic_company.config_repository import branch_or_404

        response.headers["Cache-Control"] = "no-store"
        with factory.begin() as session:
            write_actor(session, request, wid, "edit")
            row = _run(session, wid, rid)
            change = get_change(session, wid, row.change_id)
            if (payload.receipt_sha256 != row.receipt_sha256 or change.version != payload.expected_version
                    or change.preview_sha256 != payload.expected_preview_sha256
                    or change.candidate_tree_sha256 != payload.expected_candidate_tree_sha256):
                raise HTTPException(409, "Inspect the exact evaluation receipt and candidate")
            if change.state in ("open", "approved", "changes_required"):
                _current_candidate(session, change, payload)
            elif change.state == "merged":
                target = branch_or_404(session, wid, change.target_name)
                if (target.head_commit_id != change.merge_commit_id
                        or digest(read_tree(session, wid, target.head_commit_id)) != change.candidate_tree_sha256):
                    raise HTTPException(409, "Merged candidate is historical; inspect its original receipt")
            else:
                raise HTTPException(409, "Current configuration candidate required")
            security = request.app.state.security
            previous_review = session.get(EvaluationRunReviewRow, rid, populate_existing=True)
            if previous_review is not None and not _live_reviewer(session, security, previous_review):
                raise HTTPException(409, "Evaluation reviewer authority is no longer current")
            _, matches, fresh = _verified_comparison(session, security, change, row)
            return {"run_id": rid, "receipt_sha256": row.receipt_sha256,
                    "matches_recorded": matches, "comparison": fresh,
                    "recorded_review_changed": False, "runtime_activated": False}
