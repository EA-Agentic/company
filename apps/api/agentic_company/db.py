"""Workspace persistence for Slice 0."""

from datetime import date, datetime, timezone
from decimal import Decimal
import re
from uuid import uuid4

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, JSON, LargeBinary, Numeric, String, Text, UniqueConstraint, create_engine, event, false, true
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool
from agentic_company.db_role_policy import check_process_role_privileges


class Base(DeclarativeBase):
    pass


class WorkspaceRow(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    blueprint_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class ProjectRow(Base):
    """Optional work grouping inside a Workspace; independent of sites and repositories."""
    __tablename__ = "projects"
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_project_scope_id"),
        UniqueConstraint("workspace_id", "request_key", name="uq_project_request"),
        ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_project_workspace"),
        CheckConstraint("status IN ('active','archived')", name="ck_project_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    aliases: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class GoalRow(Base):
    """A measurable outcome owned by one human; observations are separate evidence."""
    __tablename__ = "workspace_goals"
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_goal_scope_id"),
        UniqueConstraint("workspace_id", "request_key", name="uq_goal_request"),
        ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_goal_workspace"),
        CheckConstraint("direction IN ('increase','decrease')", name="ck_goal_direction"),
        CheckConstraint("status IN ('active','archived')", name="ck_goal_status"),
        CheckConstraint("(direction = 'increase' AND target_value > baseline_value) OR "
                        "(direction = 'decrease' AND target_value < baseline_value)",
                        name="ck_goal_target_direction"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_principal_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    metric_name: Mapped[str] = mapped_column(String(120), nullable=False)
    metric_unit: Mapped[str] = mapped_column(String(40), nullable=False)
    baseline_value: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    target_value: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    horizon_on: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class GoalObservationRow(Base):
    """An immutable, human-reported measurement; not independent verification."""
    __tablename__ = "goal_observations"
    __table_args__ = (
        UniqueConstraint("workspace_id", "goal_id", "request_key", name="uq_goal_observation_request"),
        UniqueConstraint("workspace_id", "goal_id", "id", name="uq_goal_observation_scope_id"),
        ForeignKeyConstraint(["workspace_id", "goal_id"], ["workspace_goals.workspace_id", "workspace_goals.id"],
                             name="fk_goal_observation_scope"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    goal_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    measured_value: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    evidence_note: Mapped[str] = mapped_column(String(1000), nullable=False)
    recorded_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class GoalObservationReviewRow(Base):
    """Independent, append-only review of one exact reported value."""

    __tablename__ = "goal_observation_review_events"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "goal_id", "observation_id"],
            ["goal_observations.workspace_id", "goal_observations.goal_id", "goal_observations.id"],
            name="fk_goal_review_observation_scope"),
        UniqueConstraint("workspace_id", "observation_id", "request_key", name="uq_goal_review_request"),
        CheckConstraint("review_version > 0", name="ck_goal_review_version"),
        CheckConstraint("(verdict = 'accepted' AND evidence_json IS NOT NULL) OR "
                        "(verdict = 'rejected' AND evidence_json IS NULL)", name="ck_goal_review_evidence"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    observation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    review_version: Mapped[int] = mapped_column(Integer, primary_key=True)
    goal_id: Mapped[str] = mapped_column(String(36), nullable=False)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    reviewer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    verdict: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 default=lambda: datetime.now(timezone.utc))


class ConversationRow(Base):
    """A private conversation owned by one authenticated principal."""
    __tablename__ = "conversations"
    __table_args__ = (UniqueConstraint("workspace_id", "owner_principal_id", "request_key", name="uq_conversation_request"),
                      UniqueConstraint("workspace_id", "id", name="uq_conversation_scope_id"),
                      ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_conversation_workspace"),
                      ForeignKeyConstraint(["workspace_id", "agent_id"],
                                           ["organization_agents.workspace_id", "organization_agents.id"],
                                           name="fk_conversation_agent_scope"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    owner_principal_id: Mapped[str] = mapped_column(String(64), nullable=False)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    agent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    next_sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    assistant_mode: Mapped[bool] = mapped_column(default=False, server_default=false(), nullable=False)
    test_agent_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ConversationMessageRow(Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (UniqueConstraint("conversation_id", "request_key", name="uq_conversation_message_request"),
                      UniqueConstraint("conversation_id", "sequence", name="uq_conversation_message_sequence"),
                      UniqueConstraint("workspace_id", "conversation_id", "id", name="uq_conversation_message_scope_id"),
                      ForeignKeyConstraint(["workspace_id", "conversation_id"],
                                           ["conversations.workspace_id", "conversations.id"],
                                           name="fk_conversation_message_scope"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    conversation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    author_principal_id: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    attachments_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


ASSISTANT_PROJECT_CLARIFICATION = "ASSISTANT_PROJECT_CLARIFICATION"


class ConversationTurnRow(Base):
    """A user-requested response turn, distinct from the saved message and a model run."""
    __tablename__ = "conversation_turns"
    __table_args__ = (UniqueConstraint("conversation_id", "request_key", name="uq_turn_request"),
                      UniqueConstraint("workspace_id", "id", name="uq_turn_workspace_id"),
                      UniqueConstraint("conversation_id", "message_id", name="uq_turn_message"),
                      UniqueConstraint("run_id", name="uq_turn_run"),
                      ForeignKeyConstraint(["workspace_id", "conversation_id"],
                                           ["conversations.workspace_id", "conversations.id"],
                                           name="fk_conversation_turn_scope"),
                      ForeignKeyConstraint(["workspace_id", "conversation_id", "message_id"],
                                           ["conversation_messages.workspace_id", "conversation_messages.conversation_id",
                                            "conversation_messages.id"], name="fk_turn_message_scope"),
                      ForeignKeyConstraint(["workspace_id", "run_id"],
                                           ["model_runs.workspace_id", "model_runs.id"],
                                           name="fk_turn_run_scope"),
                      CheckConstraint("(grounding_state IS NULL AND response_evidence_json IS NULL) OR "
                                      "(grounding_state IN ('cited','conflicting_sources','no_answer','unverified') AND "
                                      "response_evidence_json IS NOT NULL)", name="ck_turn_grounding_pair"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    conversation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    message_id: Mapped[str] = mapped_column(String(36), nullable=False)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    state: Mapped[str] = mapped_column(String(24), nullable=False)
    blocked_reason: Mapped[str] = mapped_column(String(80), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("model_runs.id", name="fk_turn_run"), nullable=True)
    response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    grounding_state: Mapped[str | None] = mapped_column(String(24), nullable=True)
    response_evidence_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class AssistantActionReceiptRow(Base):
    __tablename__ = "assistant_action_receipts"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "turn_id"], ["conversation_turns.workspace_id", "conversation_turns.id"],
                             name="fk_assistant_action_turn"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    turn_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    index: Mapped[int] = mapped_column(Integer, primary_key=True)
    proposal_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), nullable=False)


class AssistantRepairIntentRow(Base):
    """One explicit choice of follow-up work for a paid Assistant turn."""
    __tablename__ = "assistant_repair_intents"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "turn_id"], ["conversation_turns.workspace_id", "conversation_turns.id"],
                             name="fk_assistant_repair_turn"),
        CheckConstraint("state IN ('waiting','saved','skipped','blocked')", name="ck_assistant_repair_state"),
    )
    turn_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="waiting", index=True)
    start_after_scope: Mapped[bool] = mapped_column(default=False, server_default=false(), nullable=False)
    work_kind: Mapped[str] = mapped_column(String(16), default="repair", server_default="repair", nullable=False)


class KnowledgeSourceRow(Base):
    """Workspace-scoped text source with explicit owner and visibility."""
    __tablename__ = "knowledge_sources"
    __table_args__ = (UniqueConstraint("workspace_id", "owner_principal_id", "request_key", name="uq_knowledge_source_request"),
                      UniqueConstraint("workspace_id", "id", name="uq_knowledge_source_scope_id"),
                      ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_knowledge_source_workspace"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    owner_principal_id: Mapped[str] = mapped_column(String(64), nullable=False)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    format: Mapped[str] = mapped_column(String(16), nullable=False)
    visibility: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    current_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    indexed_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ManagedArtifactRow(Base):
    """Small immutable, workspace-scoped upload; no host path is accepted."""
    __tablename__ = "managed_artifacts"
    __table_args__ = (UniqueConstraint("workspace_id", "owner_principal_id", "request_key", name="uq_artifact_request"),
                      UniqueConstraint("workspace_id", "id", name="uq_artifact_scope_id"),
                      ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_managed_artifact_workspace"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    owner_principal_id: Mapped[str] = mapped_column(String(64), nullable=False)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    filename: Mapped[str] = mapped_column(String(120), nullable=False)
    media_type: Mapped[str] = mapped_column(String(64), nullable=False)
    visibility: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class KnowledgeRevisionRow(Base):
    """Immutable source text, addressed by source and revision number."""
    __tablename__ = "knowledge_revisions"
    __table_args__ = (UniqueConstraint("source_id", "revision", name="uq_knowledge_revision_number"),
                      UniqueConstraint("source_id", "request_key", name="uq_knowledge_revision_request"),
                      ForeignKeyConstraint(["workspace_id", "source_id"],
                                           ["knowledge_sources.workspace_id", "knowledge_sources.id"],
                                           name="fk_knowledge_revision_source_scope"),
                      ForeignKeyConstraint(["workspace_id", "artifact_id"],
                                           ["managed_artifacts.workspace_id", "managed_artifacts.id"],
                                           name="fk_knowledge_revision_artifact_scope"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(String(36), ForeignKey("knowledge_sources.id", name="fk_knowledge_revision_source"), nullable=False, index=True)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    artifact_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    parser_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class KnowledgeImprovementRow(Base):
    """Owner-private proposal pinned to a Knowledge revision and its evidence."""
    __tablename__ = "knowledge_improvements"
    __table_args__ = (
        UniqueConstraint("source_id", "request_key", name="uq_knowledge_improvement_request"),
        ForeignKeyConstraint(["workspace_id", "source_id"], ["knowledge_sources.workspace_id", "knowledge_sources.id"],
                             name="fk_knowledge_improvement_source"),
        ForeignKeyConstraint(["source_id", "base_revision"], ["knowledge_revisions.source_id", "knowledge_revisions.revision"],
                             name="fk_knowledge_improvement_base"),
        Index("ix_knowledge_improvement_source", "source_id", "created_at", "id"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    owner_principal_id: Mapped[str] = mapped_column(String(64), nullable=False)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    review_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    base_version: Mapped[int] = mapped_column(Integer, nullable=False)
    base_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    base_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    applied_revision: Mapped[int | None] = mapped_column(Integer)
    reverted_revision: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                default=lambda: datetime.now(timezone.utc))


class KnowledgeImportRow(Base):
    __tablename__ = "knowledge_import_jobs"
    __table_args__ = (
        UniqueConstraint("workspace_id", "owner_principal_id", "request_key", name="uq_knowledge_import_request"),
        ForeignKeyConstraint(["workspace_id", "artifact_id"], ["managed_artifacts.workspace_id", "managed_artifacts.id"],
                             name="fk_knowledge_import_artifact_scope"),
        ForeignKeyConstraint(["workspace_id", "source_id"], ["knowledge_sources.workspace_id", "knowledge_sources.id"],
                             name="fk_knowledge_import_source_scope"),
        CheckConstraint("state IN ('queued','processing','completed','failed','cancelled')", name="ck_knowledge_import_state"),
        ForeignKeyConstraint(["workspace_id", "target_source_id"], ["knowledge_sources.workspace_id", "knowledge_sources.id"],
                             name="fk_knowledge_import_target_scope"),
        CheckConstraint("(target_source_id IS NULL AND expected_source_version IS NULL) OR "
                        "(target_source_id IS NOT NULL AND expected_source_version IS NOT NULL AND expected_source_version >= 1)",
                        name="ck_knowledge_import_target_pair"),
        CheckConstraint("result_revision IS NULL OR result_revision >= 1", name="ck_knowledge_import_result_revision"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    owner_principal_id: Mapped[str] = mapped_column(String(64), nullable=False)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    artifact_id: Mapped[str] = mapped_column(String(36), nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    source_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    target_source_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    expected_source_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    result_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    state: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class KnowledgeChunkRow(Base):
    """Derived normalized index for the current source revision only."""
    __tablename__ = "knowledge_chunks"
    __table_args__ = (UniqueConstraint("source_id", "revision", "ordinal", name="uq_knowledge_chunk_order"),
                      ForeignKeyConstraint(["workspace_id", "source_id"],
                                           ["knowledge_sources.workspace_id", "knowledge_sources.id"],
                                           name="fk_knowledge_chunk_source_scope"),
                      ForeignKeyConstraint(["source_id", "revision"],
                                           ["knowledge_revisions.source_id", "knowledge_revisions.revision"],
                                           name="fk_knowledge_chunk_revision"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    start_char: Mapped[int] = mapped_column(Integer, nullable=False)
    end_char: Mapped[int] = mapped_column(Integer, nullable=False)
    normalized_content: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    parser_version: Mapped[str] = mapped_column(String(24), nullable=False)


class MemoryRecordRow(Base):
    """Owner-controlled memory identity; model proposals never auto-activate it."""
    __tablename__ = "memory_records"
    __table_args__ = (UniqueConstraint("workspace_id", "owner_principal_id", "request_key", name="uq_memory_request"),
                      UniqueConstraint("workspace_id", "id", name="uq_memory_scope_id"),
                      ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_memory_record_workspace"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    owner_principal_id: Mapped[str] = mapped_column(String(64), nullable=False)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    visibility: Mapped[str] = mapped_column(String(16), nullable=False, default="private")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    current_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class MemoryRevisionRow(Base):
    """Immutable user-confirmed memory text with provenance and explicit expiry."""
    __tablename__ = "memory_revisions"
    __table_args__ = (UniqueConstraint("record_id", "revision", name="uq_memory_revision_number"),
                      UniqueConstraint("record_id", "request_key", name="uq_memory_revision_request"),
                      ForeignKeyConstraint(["workspace_id", "record_id"],
                                           ["memory_records.workspace_id", "memory_records.id"],
                                           name="fk_memory_revision_record_scope"),
                      ForeignKeyConstraint(["workspace_id", "source_turn_id"],
                                           ["conversation_turns.workspace_id", "conversation_turns.id"],
                                           name="fk_memory_revision_turn_scope"),
                      CheckConstraint("(source_turn_id IS NULL AND source_response_sha256 IS NULL) OR "
                                      "(source_turn_id IS NOT NULL AND source_response_sha256 IS NOT NULL)",
                                      name="ck_memory_source_pair"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    record_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    supersedes_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence_basis: Mapped[str] = mapped_column(String(24), nullable=False)
    source_turn_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source_response_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    message_excerpts_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ModelConnectionRow(Base):
    """Provider metadata and encrypted, write-only credential envelope."""
    __tablename__ = "model_connections"
    __table_args__ = (UniqueConstraint("workspace_id", "request_key", name="uq_model_connection_request"),
                      UniqueConstraint("workspace_id", "id", name="uq_model_connection_scope_id"),
                      ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_model_connection_workspace"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    transport: Mapped[str] = mapped_column(String(32), nullable=False)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    credential_envelope: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    worker_lock: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ModelProfileRow(Base):
    """A model selection referencing one saved provider, not proof of availability."""
    __tablename__ = "model_profiles"
    __table_args__ = (UniqueConstraint("workspace_id", "request_key", name="uq_model_profile_request"),
                      UniqueConstraint("connection_id", "model_id", name="uq_connection_model_id"),
                      UniqueConstraint("workspace_id", "id", name="uq_model_profile_scope_id"),
                      UniqueConstraint("workspace_id", "connection_id", "id", name="uq_model_profile_connection_scope_id"),
                      ForeignKeyConstraint(["workspace_id", "connection_id"],
                                           ["model_connections.workspace_id", "model_connections.id"],
                                           name="fk_model_profile_connection_scope"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    connection_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    request_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    model_id: Mapped[str] = mapped_column(String(200), nullable=False)
    image_input_enabled: Mapped[bool] = mapped_column(nullable=False, server_default=false())
    tool_calling_enabled: Mapped[bool] = mapped_column(nullable=False, server_default=true())
    structured_output_enabled: Mapped[bool] = mapped_column(nullable=False, server_default=false())
    response_model_id: Mapped[str | None] = mapped_column(String(200))
    connection_version: Mapped[int] = mapped_column(Integer, nullable=False)
    minimum_price_revision: Mapped[int | None] = mapped_column(Integer)
    minimum_capacity_revision: Mapped[int | None] = mapped_column(Integer)
    reasoning_effort: Mapped[str] = mapped_column(String(16), nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    worker_lock: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class AgentModelBindingRow(Base):
    """Registered model selection for an agent; it does not launch execution."""
    __tablename__ = "agent_model_bindings"
    __table_args__ = (ForeignKeyConstraint(["workspace_id", "agent_id"],
                                           ["organization_agents.workspace_id", "organization_agents.id"],
                                           name="fk_model_binding_agent_scope"),
                      ForeignKeyConstraint(["workspace_id", "model_id"],
                                           ["model_profiles.workspace_id", "model_profiles.id"],
                                           name="fk_model_binding_profile_scope"))
    agent_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    model_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    worker_lock: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")


class AgentModelPresetRow(Base):
    """An operator-reviewed task preset mapped to one explicit model profile."""
    __tablename__ = "agent_model_presets"
    __table_args__ = (
        UniqueConstraint("workspace_id", "agent_id", "preset_key", name="uq_agent_model_preset_key"),
        UniqueConstraint("workspace_id", "id", name="uq_agent_model_preset_scope_id"),
        CheckConstraint(
            "preset_key IN ('economy','balanced','vision','tool_use','structured_output')",
            name="ck_agent_model_preset_key",
        ),
        ForeignKeyConstraint(["workspace_id", "agent_id"],
                             ["organization_agents.workspace_id", "organization_agents.id"],
                             name="fk_agent_model_preset_agent_scope"),
        ForeignKeyConstraint(["workspace_id", "model_profile_id"],
                             ["model_profiles.workspace_id", "model_profiles.id"],
                             name="fk_agent_model_preset_profile_scope"),
        Index("ix_agent_model_presets_agent_enabled", "workspace_id", "agent_id", "enabled"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(String(36), nullable=False)
    preset_key: Mapped[str] = mapped_column(String(24), nullable=False)
    model_profile_id: Mapped[str] = mapped_column(String(36), nullable=False)
    required_capabilities_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc),
    )


class ModelBudgetRow(Base):
    """Independent fixed USD and Codex credit balances for one workspace."""
    __tablename__ = "model_budgets"
    __table_args__ = (ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_model_budget_workspace"),)
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    limit_microusd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reserved_microusd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    spent_microusd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    limit_microcredits: Mapped[int | None] = mapped_column(BigInteger)
    reserved_microcredits: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    spent_microcredits: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class ModelBudgetReservationRow(Base):
    __tablename__ = "model_budget_reservations"
    __table_args__ = (UniqueConstraint("workspace_id", "run_id", name="uq_model_budget_workspace_run"),
                      ForeignKeyConstraint(["workspace_id", "run_id"],
                                           ["model_runs.workspace_id", "model_runs.id"],
                                           name="fk_model_reservation_run_scope",
                                           deferrable=True, initially="DEFERRED"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    reserved_microusd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    actual_microusd: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reserved_microcredits: Mapped[int | None] = mapped_column(BigInteger)
    actual_microcredits: Mapped[int | None] = mapped_column(BigInteger)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="reserved")


class McpServerRow(Base):
    __tablename__ = "mcp_servers"
    __table_args__ = (UniqueConstraint("workspace_id", "endpoint", name="uq_mcp_server_endpoint"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(500), nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    catalog_json: Mapped[str | None] = mapped_column(Text)
    catalog_sha256: Mapped[str | None] = mapped_column(String(64))


class ModelRunRow(Base):
    """Persisted dispatch intent, separate from Task and conversation status."""
    __tablename__ = "model_runs"
    __table_args__ = (UniqueConstraint("workspace_id", "request_key", name="uq_model_run_request"),
                      UniqueConstraint("workspace_id", "id", name="uq_model_run_scope_id"),
                      ForeignKeyConstraint(["workspace_id", "agent_id"],
                                           ["organization_agents.workspace_id", "organization_agents.id"],
                                           name="fk_model_run_agent_scope"),
                      ForeignKeyConstraint(["workspace_id", "price_revision_id"],
                                           ["model_price_revisions.workspace_id", "model_price_revisions.id"],
                                           name="fk_model_run_price_scope"),
                      ForeignKeyConstraint(["workspace_id", "capacity_revision_id"],
                                           ["model_capacity_revisions.workspace_id", "model_capacity_revisions.id"],
                                           name="fk_model_run_capacity_scope"),
                      ForeignKeyConstraint(["workspace_id", "tool_grant_id"],
                                           ["tool_grants.workspace_id", "tool_grants.id"],
                                           name="fk_model_run_tool_grant_scope"),
                      ForeignKeyConstraint(["workspace_id", "resume_from_run_id"],
                                           ["model_runs.workspace_id", "model_runs.id"],
                                           name="fk_model_run_resume_scope", ondelete="RESTRICT"),
                      CheckConstraint("(reference_claims_json IS NULL AND reference_preview_sha256 IS NULL) OR "
                                      "(reference_claims_json IS NOT NULL AND reference_preview_sha256 IS NOT NULL)",
                                      name="ck_model_run_reference_pair"),
                      CheckConstraint("(native_policy_json IS NULL) = (native_policy_sha256 IS NULL)",
                                      name="ck_model_run_native_policy_pair"),
                      CheckConstraint("(resume_from_run_id IS NULL) = (resume_checkpoint_sha256 IS NULL)",
                                      name="ck_model_run_resume_pair"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    agent_id: Mapped[str] = mapped_column(String(36), nullable=False)
    budget_microusd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    budget_microcredits: Mapped[int | None] = mapped_column(BigInteger)
    config_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    context_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    prompt_skill_pins_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    attachment_manifest_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reference_claims_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_preview_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    price_revision_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("model_price_revisions.id", name="fk_run_price_revision"), nullable=True)
    capacity_revision_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    tool_grant_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    native_policy_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    native_policy_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resume_from_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    resume_checkpoint_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_token_bound: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_token_bound: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_tokens_used: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens_used: Mapped[int | None] = mapped_column(Integer, nullable=True)
    usage_steps_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_call_limit: Mapped[int | None] = mapped_column(Integer)
    dispatch_protocol: Mapped[int | None] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    stop_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    stop_reason: Mapped[str | None] = mapped_column(String(24), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))




class NativeDecisionRow(Base):
    """Immutable typed result or input request attached to one completed native Run."""
    __tablename__ = "native_decisions"
    __table_args__ = (
        UniqueConstraint("workspace_id", "run_id", name="uq_native_decision_run_scope"),
        ForeignKeyConstraint(["workspace_id", "turn_id"],
                             ["conversation_turns.workspace_id", "conversation_turns.id"],
                             name="fk_native_decision_turn_scope", ondelete="CASCADE"),
        ForeignKeyConstraint(["workspace_id", "run_id"],
                             ["model_runs.workspace_id", "model_runs.id"],
                             name="fk_native_decision_run_scope", ondelete="CASCADE"),
        CheckConstraint("kind IN ('final', 'input_required')", name="ck_native_decision_kind"),
        CheckConstraint("schema_version = 1", name="ck_native_decision_schema_version"),
        CheckConstraint("length(decision_sha256) = 64", name="ck_native_decision_sha256"),
        Index("ix_native_decisions_workspace_kind_created", "workspace_id", "kind", "created_at"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    turn_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    decision_json: Mapped[str] = mapped_column(Text, nullable=False)
    decision_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

class ModelRunCallRow(Base):
    """A send fence and its receipt for one bounded provider call."""
    __tablename__ = "model_run_calls"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "run_id"], ["model_runs.workspace_id", "model_runs.id"],
                             name="fk_model_run_call_scope"),
        CheckConstraint("sequence BETWEEN 1 AND 4", name="ck_model_run_call_sequence"),
        CheckConstraint(
            "(state = 'started' AND finished_at IS NULL AND input_tokens IS NULL AND output_tokens IS NULL) OR "
            "(state = 'not_sent' AND finished_at IS NOT NULL AND input_tokens IS NULL AND output_tokens IS NULL) OR "
            "(state = 'recorded' AND finished_at IS NOT NULL AND input_tokens IS NOT NULL "
            "AND output_tokens IS NOT NULL AND input_tokens >= 0 AND output_tokens >= 0)",
            name="ck_model_run_call_receipt"),
        CheckConstraint("(context_manifest_json IS NULL) = (context_manifest_sha256 IS NULL)",
                        name="ck_model_call_context_pair"),
        CheckConstraint(
            "(tool_call_id IS NULL AND tool_key IS NULL AND tool_proposal_sha256 IS NULL AND tool_invocation_id IS NULL) OR "
            "(tool_call_id IS NOT NULL AND tool_key IS NOT NULL AND tool_proposal_sha256 IS NOT NULL)",
            name="ck_model_call_tool_proposal_pair"),
    )
    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 default=lambda: datetime.now(timezone.utc))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    context_manifest_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    context_manifest_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tool_call_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    tool_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    tool_proposal_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tool_invocation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class ModelPriceRevisionRow(Base):
    """Administrator-declared per-million-token prices, not provider verification."""
    __tablename__ = "model_price_revisions"
    __table_args__ = (UniqueConstraint("workspace_id", "model_profile_id", "revision", name="uq_model_price_revision"),
                      UniqueConstraint("workspace_id", "id", name="uq_model_price_scope_id"),
                      ForeignKeyConstraint(["workspace_id", "connection_id"],
                                           ["model_connections.workspace_id", "model_connections.id"],
                                           name="fk_model_price_connection_scope"),
                      ForeignKeyConstraint(["workspace_id", "connection_id", "model_profile_id"],
                                           ["model_profiles.workspace_id", "model_profiles.connection_id",
                                            "model_profiles.id"], name="fk_model_price_profile_scope"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    connection_id: Mapped[str] = mapped_column(String(36), nullable=False)
    model_profile_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    input_microusd_per_million: Mapped[int] = mapped_column(BigInteger, nullable=False)
    output_microusd_per_million: Mapped[int] = mapped_column(BigInteger, nullable=False)
    input_microcredits_per_million: Mapped[int | None] = mapped_column(BigInteger)
    output_microcredits_per_million: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ModelCapacityRevisionRow(Base):
    """Immutable operator-attested context limits, separate from provider discovery."""
    __tablename__ = "model_capacity_revisions"
    __table_args__ = (UniqueConstraint("workspace_id", "model_profile_id", "revision", name="uq_model_capacity_revision"),
                      UniqueConstraint("workspace_id", "id", name="uq_model_capacity_scope_id"),
                      ForeignKeyConstraint(["workspace_id", "connection_id", "model_profile_id"],
                                           ["model_profiles.workspace_id", "model_profiles.connection_id",
                                            "model_profiles.id"], name="fk_model_capacity_profile_scope"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    connection_id: Mapped[str] = mapped_column(String(36), nullable=False)
    model_profile_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    context_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    source_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    confirmed_by_principal_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


def make_session_factory(database_url: str, *, expected_role: str | None = None):
    options = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
        if ":memory:" in database_url:
            options["poolclass"] = StaticPool
    engine = create_engine(database_url, **options)
    if expected_role is not None:
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", expected_role):
            raise ValueError("Invalid expected database role")
        if engine.dialect.name != "postgresql":
            raise RuntimeError("Database role guard requires PostgreSQL")

        @event.listens_for(engine, "connect")
        def verify_database_role(connection, _record):
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT current_user")
                    if cursor.fetchone()[0] != expected_role:
                        raise RuntimeError("Database connection has the wrong process role")
                    check_process_role_privileges(cursor, expected_role)
            finally:
                # The guard's SELECTs start a DBAPI transaction before SQLAlchemy
                # takes ownership. A fresh checkout must be free to set isolation.
                connection.rollback()
    return engine, sessionmaker(engine, expire_on_commit=False)


class RepositorySourceRow(Base):
    """User-linked Git source; registration does not clone or verify access."""

    __tablename__ = "repository_sources"
    __table_args__ = (UniqueConstraint("workspace_id", "url", name="uq_repository_workspace_url"),
                      UniqueConstraint("workspace_id", "id", name="uq_repository_scope_id"),
                      ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_repository_workspace"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    connection_state: Mapped[str] = mapped_column(String(32), default="unverified", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class RepositoryCheckoutRow(Base):
    """Canonical, durable registration of a managed source checkout."""

    __tablename__ = "repository_checkouts"
    __table_args__ = (UniqueConstraint("source_id", name="uq_checkout_source"),
                      UniqueConstraint("workspace_id", "id", name="uq_checkout_scope_id"),
                      ForeignKeyConstraint(["workspace_id", "source_id"],
                                           ["repository_sources.workspace_id", "repository_sources.id"],
                                           name="fk_checkout_source_scope"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    credential_profile: Mapped[str | None] = mapped_column(String(64), nullable=True)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    revision_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stack_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class GitWorktreeRow(Base):
    """A uniquely identified task worktree managed by the single worker."""

    __tablename__ = "git_worktrees"
    __table_args__ = (UniqueConstraint("checkout_id", "task_label", name="uq_worktree_checkout_task"),
                      UniqueConstraint("workspace_id", "id", name="uq_worktree_scope_id"),
                      ForeignKeyConstraint(["workspace_id", "checkout_id"],
                                           ["repository_checkouts.workspace_id", "repository_checkouts.id"],
                                           name="fk_worktree_checkout_scope"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    checkout_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    task_label: Mapped[str] = mapped_column(String(64), nullable=False)
    branch: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    revision_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class MissionRow(Base):
    """Canonical mission intent and proposal, independent of LangGraph checkpoints."""

    __tablename__ = "missions"
    __table_args__ = (UniqueConstraint("workspace_id", "id", name="uq_mission_workspace_identity"),
                      ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_mission_workspace"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="draft", index=True)
    proposal_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class GoalMissionLinkRow(Base):
    """The Goal a Mission contributes work toward."""

    __tablename__ = "goal_mission_links"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "goal_id"], ["workspace_goals.workspace_id", "workspace_goals.id"],
                             name="fk_goal_mission_goal_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id"], ["missions.workspace_id", "missions.id"],
                             name="fk_goal_mission_mission_scope"),
        UniqueConstraint("workspace_id", "request_key", name="uq_goal_mission_request"),
        Index("ix_goal_mission_links_goal", "workspace_id", "goal_id", "created_at", "mission_id"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    mission_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    goal_id: Mapped[str] = mapped_column(String(36), nullable=False)
    request_key: Mapped[str | None] = mapped_column(String(36))
    linked_by_principal_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 default=lambda: datetime.now(timezone.utc))


class MissionPlanningJobRow(Base):
    """Durable local-dev planning queue; keeps leases separate from business state.

    Each mission has at most one logical planning job. Retry updates that job,
    never creates a second concurrent task for the same mission.
    """

    __tablename__ = "mission_planning_jobs"
    __table_args__ = (ForeignKeyConstraint(["workspace_id", "mission_id"],
                                           ["missions.workspace_id", "missions.id"], name="fk_planning_job_mission_scope"),)

    mission_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class MissionPlanModelRunRow(Base):
    __tablename__ = "mission_plan_model_runs"
    __table_args__ = (
        UniqueConstraint("workspace_id", "mission_id", "request_key", name="uq_mission_plan_model_request"),
        ForeignKeyConstraint(["workspace_id", "mission_id"], ["missions.workspace_id", "missions.id"],
                             name="fk_mission_plan_model_mission"),
        ForeignKeyConstraint(["workspace_id", "turn_id"], ["conversation_turns.workspace_id", "conversation_turns.id"],
                             name="fk_mission_plan_model_turn"),
        ForeignKeyConstraint(["workspace_id", "run_id"], ["model_runs.workspace_id", "model_runs.id"],
                             name="fk_mission_plan_model_run"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    mission_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    attempt: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    turn_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)


class MissionApprovalRow(Base):
    """Exact plan snapshot approved for this mission. Single approved revision in MVP."""

    __tablename__ = "mission_approvals"
    __table_args__ = (ForeignKeyConstraint(["workspace_id", "mission_id"],
                                           ["missions.workspace_id", "missions.id"], name="fk_approval_mission_scope"),)

    mission_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    plan_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class MissionExecutionRow(Base):
    """A single approved, bounded file replacement. Never implies release or DONE."""

    __tablename__ = "mission_executions"
    __table_args__ = (UniqueConstraint("mission_id", name="uq_execution_mission"),
                      UniqueConstraint("workspace_id", "mission_id", "worktree_id", "id",
                                       name="uq_execution_target_scope"),
                      ForeignKeyConstraint(["workspace_id", "mission_id"],
                                           ["missions.workspace_id", "missions.id"], name="fk_execution_mission_scope"),
                      ForeignKeyConstraint(["workspace_id", "worktree_id"],
                                           ["git_worktrees.workspace_id", "git_worktrees.id"], name="fk_execution_worktree_scope"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    mission_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    worktree_id: Mapped[str] = mapped_column(String(36), nullable=False)
    plan_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_path: Mapped[str] = mapped_column(String(400), nullable=False)
    expected_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    replacement: Mapped[str] = mapped_column(Text, nullable=False)
    replacement_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    control_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class AgentProfileRow(Base):
    """Organization capability profile (not a running LLM process)."""

    __tablename__ = "organization_agents"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_workspace_agent_name"),
                      UniqueConstraint("workspace_id", "id", name="uq_agent_scope_id"),
                      ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_agent_workspace"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(120), nullable=False)
    capabilities_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    skill_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    knowledge_policy_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    knowledge_policy_revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    model_profile: Mapped[str | None] = mapped_column(String(120), nullable=True)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    worker_lock: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class WorkspaceAssistantRow(Base):
    __tablename__ = "workspace_assistant_settings"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "agent_id"], ["organization_agents.workspace_id", "organization_agents.id"],
                             name="fk_workspace_assistant_agent_scope"),
    )
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), primary_key=True)
    agent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)


class OrganizationTeamRow(Base):
    __tablename__ = "organization_teams"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_workspace_team_name"),
                      UniqueConstraint("workspace_id", "id", name="uq_team_scope_id"),
                      ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_team_workspace"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    template_application_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class OrganizationMembershipRow(Base):
    __tablename__ = "organization_memberships"
    __table_args__ = (UniqueConstraint("team_id", "agent_id", name="uq_team_agent"),
                      ForeignKeyConstraint(["workspace_id", "team_id"],
                                           ["organization_teams.workspace_id", "organization_teams.id"],
                                           name="fk_membership_team_scope"),
                      ForeignKeyConstraint(["workspace_id", "agent_id"],
                                           ["organization_agents.workspace_id", "organization_agents.id"],
                                           name="fk_membership_agent_scope"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    team_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)


class OrganizationRelationRow(Base):
    __tablename__ = "organization_relations"
    __table_args__ = (UniqueConstraint("workspace_id", "source_id", "target_id", "kind",
                                       name="uq_org_relation"),
                      ForeignKeyConstraint(["workspace_id", "source_id"],
                                           ["organization_agents.workspace_id", "organization_agents.id"],
                                           name="fk_org_relation_source_scope"),
                      ForeignKeyConstraint(["workspace_id", "target_id"],
                                           ["organization_agents.workspace_id", "organization_agents.id"],
                                           name="fk_org_relation_target_scope"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(String(36), nullable=False)


class OrganizationTemplateRow(Base):
    """Custom template manifests; builtin templates are data and can be copied."""

    __tablename__ = "organization_templates"
    __table_args__ = (
        UniqueConstraint("workspace_id", "name", "version", name="uq_org_template_version"),
        ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_org_template_workspace"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    definition_json: Mapped[str] = mapped_column(Text, nullable=False)


class MissionOwnerRow(Base):
    __tablename__ = "mission_owners"
    __table_args__ = (ForeignKeyConstraint(["workspace_id", "mission_id"],
                                           ["missions.workspace_id", "missions.id"], name="fk_mission_owner_mission_scope"),
                      ForeignKeyConstraint(["workspace_id", "agent_id"],
                                           ["organization_agents.workspace_id", "organization_agents.id"],
                                           name="fk_mission_owner_agent_scope"))

    mission_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(String(36), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class CollaborationRequestRow(Base):
    __tablename__ = "collaboration_requests"
    __table_args__ = (
        UniqueConstraint("workspace_id", "request_key", name="uq_collaboration_key"),
        UniqueConstraint("workspace_id", "id", name="uq_collaboration_workspace_id"),
        UniqueConstraint("workspace_id", "mission_id", "id", name="uq_collaboration_mission_id"),
        ForeignKeyConstraint(["workspace_id", "mission_id"], ["missions.workspace_id", "missions.id"],
                             name="fk_collaboration_mission_scope"),
        ForeignKeyConstraint(["workspace_id", "from_agent_id"],
                             ["organization_agents.workspace_id", "organization_agents.id"],
                             name="fk_collaboration_sender_scope"),
        ForeignKeyConstraint(["workspace_id", "to_agent_id"],
                             ["organization_agents.workspace_id", "organization_agents.id"],
                             name="fk_collaboration_recipient_scope"),
        ForeignKeyConstraint(["workspace_id", "parent_id"],
                             ["collaboration_requests.workspace_id", "collaboration_requests.id"],
                             name="fk_collaboration_parent_scope"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    mission_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    parent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    from_agent_id: Mapped[str] = mapped_column(String(36), nullable=False)
    to_agent_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    request_key: Mapped[str] = mapped_column(String(120), nullable=False)
    purpose: Mapped[str] = mapped_column(String(800), nullable=False)
    expected_result: Mapped[str] = mapped_column(String(800), nullable=False)
    hops: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    response: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class CollaborationRunRow(Base):
    """At most one bounded, durable advisory run for each consultation."""

    __tablename__ = "collaboration_runs"
    __table_args__ = (ForeignKeyConstraint(
        ["workspace_id", "collaboration_id"], ["collaboration_requests.workspace_id", "collaboration_requests.id"],
        name="fk_collaboration_run_request_scope"),)

    collaboration_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    trace_json: Mapped[str | None] = mapped_column(Text, nullable=True)


class AdvisoryModelHandoffRow(Base):
    """One bounded transfer from a claimed consultation to the Model Worker."""

    __tablename__ = "advisory_model_handoffs"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "collaboration_id"],
            ["collaboration_requests.workspace_id", "collaboration_requests.id"], name="fk_advisory_model_request_scope"),
        ForeignKeyConstraint(["workspace_id", "agent_id"], ["organization_agents.workspace_id", "organization_agents.id"],
                             name="fk_advisory_model_agent_scope"),
        ForeignKeyConstraint(["workspace_id", "model_run_id"], ["model_runs.workspace_id", "model_runs.id"],
                             name="fk_advisory_model_run_scope"),
        UniqueConstraint("model_run_id", name="uq_advisory_model_run"),
        Index("ix_advisory_model_pending", "state", "expires_at"),
        CheckConstraint("state IN ('queued','dispatching','completed','blocked','unknown','cancelled','invalid')",
                        name="ck_advisory_model_state"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    collaboration_id: Mapped[str] = mapped_column(String(36), nullable=False)
    agent_id: Mapped[str] = mapped_column(String(36), nullable=False)
    agent_version: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    messages_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_context_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_context_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    model_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    state: Mapped[str] = mapped_column(String(16), nullable=False, server_default="queued")
    answer_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)


class SkillRevisionRow(Base):
    """Immutable scoped prompt Skill with mutable evaluation metadata.

    A revision itself cannot edit code, grant tools, or authorize a deployment.
    """
    __tablename__ = "skill_revisions"
    __table_args__ = (
        UniqueConstraint("workspace_id", "slug", "version", name="uq_skill_revision"),
        UniqueConstraint("workspace_id", "slug", "id", name="uq_skill_revision_scope"),
        ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_skill_revision_workspace"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    manifest_json: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    evaluation_state: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    evaluation_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class ActiveSkillRow(Base):
    """Workspace-scoped active pointer; immutable revisions permit safe rollback."""
    __tablename__ = "active_skills"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_active_skill_workspace"),
        ForeignKeyConstraint(["workspace_id", "slug", "revision_id"],
                             ["skill_revisions.workspace_id", "skill_revisions.slug", "skill_revisions.id"],
                             name="fk_active_skill_revision_scope"),
    )

    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    revision_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    generation: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class SkillImprovementRow(Base):
    """A private proposal and its exact model comparisons before shared activation."""

    __tablename__ = "skill_improvements"
    __table_args__ = (
        UniqueConstraint("workspace_id", "requested_by", "request_key", name="uq_skill_improvement_request"),
        UniqueConstraint("workspace_id", "requested_by", "source_event_id", "base_generation",
                         "slug", name="uq_skill_improvement_target"),
        ForeignKeyConstraint(["workspace_id", "slug", "base_revision_id"],
                             ["skill_revisions.workspace_id", "skill_revisions.slug", "skill_revisions.id"],
                             name="fk_improvement_base_skill"),
        ForeignKeyConstraint(["workspace_id", "slug", "applied_revision_id"],
                             ["skill_revisions.workspace_id", "skill_revisions.slug", "skill_revisions.id"],
                             name="fk_improvement_applied_skill"),
        ForeignKeyConstraint(["workspace_id", "project_id"], ["projects.workspace_id", "projects.id"],
                             name="fk_improvement_project"),
        *(
            ForeignKeyConstraint(["workspace_id", turn], ["conversation_turns.workspace_id", "conversation_turns.id"],
                                 name=f"fk_improvement_{turn}")
            for turn in ("proposal_turn_id", "baseline_turn_id", "candidate_turn_id")
        ),
        Index("ix_skill_improvement_owner", "workspace_id", "requested_by", "created_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    requested_by: Mapped[str] = mapped_column(String(64), nullable=False)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    source_event_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mission_task_events.id", name="fk_improvement_source_event"), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    project_id: Mapped[str | None] = mapped_column(String(36))
    slug: Mapped[str] = mapped_column(String(64), nullable=False)
    base_revision_id: Mapped[str] = mapped_column(String(36), nullable=False)
    base_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    proposal_turn_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    baseline_turn_id: Mapped[str | None] = mapped_column(String(36), unique=True)
    candidate_turn_id: Mapped[str | None] = mapped_column(String(36), unique=True)
    candidate_sha256: Mapped[str | None] = mapped_column(String(64))
    evaluation_suite_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evaluation_suite_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    applied_revision_id: Mapped[str | None] = mapped_column(String(36))
    activation_sha256: Mapped[str | None] = mapped_column(String(64))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class SkillActivationEventRow(Base):
    """Append-only local-owner intent journal; not authenticated actor proof."""
    __tablename__ = "skill_activation_events"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_skill_event_workspace"),
        ForeignKeyConstraint(["workspace_id", "slug", "previous_revision_id"],
                             ["skill_revisions.workspace_id", "skill_revisions.slug", "skill_revisions.id"],
                             name="fk_skill_event_previous_revision_scope"),
        ForeignKeyConstraint(["workspace_id", "slug", "new_revision_id"],
                             ["skill_revisions.workspace_id", "skill_revisions.slug", "skill_revisions.id"],
                             name="fk_skill_event_new_revision_scope"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    previous_revision_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    new_revision_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    previous_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    new_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    event_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class MissionPatchDraftRow(Base):
    """One bounded, opt-in patch suggestion per Mission; not an applied change.

    The snapshot job has no model credentials; the model job has no repository
    filesystem. Neither worker can approve its own output or release a change.
    """
    __tablename__ = "mission_patch_drafts"
    __table_args__ = (
        UniqueConstraint("workspace_id", "mission_id", "worktree_id", "id", name="uq_patch_target_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id"], ["missions.workspace_id", "missions.id"],
                             name="fk_patch_draft_mission_scope"),
        ForeignKeyConstraint(["workspace_id", "worktree_id"], ["git_worktrees.workspace_id", "git_worktrees.id"],
                             name="fk_patch_draft_worktree_scope"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    mission_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    worktree_id: Mapped[str] = mapped_column(String(36), nullable=False)
    file_path: Mapped[str] = mapped_column(String(300), nullable=False)
    instruction: Mapped[str] = mapped_column(Text, nullable=False)
    requested_by_principal_id: Mapped[str | None] = mapped_column(String(64))
    accepted_by_principal_id: Mapped[str | None] = mapped_column(String(64))
    plan_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    phase: Mapped[str] = mapped_column(String(16), nullable=False, default="snapshot")
    snapshot_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    snapshot_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    replacement: Mapped[str | None] = mapped_column(Text, nullable=True)
    replacement_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_tests_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    snapshot_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    model_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class QAAuditRow(Base):
    """Independent static QA queue; never represents functional test PASS.

    One immutable execution binding per row. A changed artifact requires a
    separate execution/revision, never silent retargeting of existing QA.
    """
    __tablename__ = "qa_static_audits"
    __table_args__ = (ForeignKeyConstraint(
        ["workspace_id", "mission_id", "worktree_id", "execution_id"],
        ["mission_executions.workspace_id", "mission_executions.mission_id",
         "mission_executions.worktree_id", "mission_executions.id"],
        name="fk_static_qa_execution_target_scope"),)

    execution_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    mission_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    worktree_id: Mapped[str] = mapped_column(String(36), nullable=False)
    plan_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_path: Mapped[str] = mapped_column(String(400), nullable=False)
    applied_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    report_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class MissionTaskRow(Base):
    """Canonical business task; reviewed advisory work is NOT a released change."""
    __tablename__ = "mission_tasks"
    __table_args__ = (UniqueConstraint("workspace_id", "id", name="uq_task_workspace_identity"),
                      UniqueConstraint("workspace_id", "mission_id", "id", name="uq_task_scope_identity"),
                      UniqueConstraint("mission_id", "task_key", name="uq_mission_task_key"),
                      UniqueConstraint("workspace_id", "request_key", name="uq_workspace_task_request"),
                      ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_task_workspace"),
                      ForeignKeyConstraint(["workspace_id", "mission_id"],
                                           ["missions.workspace_id", "missions.id"], name="fk_task_mission_scope"),
                      ForeignKeyConstraint(["workspace_id", "owner_agent_id"],
                                           ["organization_agents.workspace_id", "organization_agents.id"],
                                           name="fk_task_owner_scope"),
                      ForeignKeyConstraint(["workspace_id", "origin_turn_id"],
                                           ["conversation_turns.workspace_id", "conversation_turns.id"],
                                           name="fk_task_origin_turn_scope"),
                      ForeignKeyConstraint(["workspace_id", "mission_id", "contract_revision"],
                                           ["mission_contract_revisions.workspace_id",
                                            "mission_contract_revisions.mission_id",
                                            "mission_contract_revisions.revision"],
                                           name="fk_task_contract_revision"),
                      CheckConstraint("(origin_turn_id IS NULL AND origin_response_sha256 IS NULL) OR "
                                      "(origin_turn_id IS NOT NULL AND origin_response_sha256 IS NOT NULL)",
                                      name="ck_task_origin_pair"),
                      CheckConstraint("(contract_revision IS NULL AND contract_sha256 IS NULL) OR "
                                      "(contract_revision IS NOT NULL AND contract_sha256 IS NOT NULL)",
                                      name="ck_task_contract_revision_pair"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    mission_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    plan_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    contract_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contract_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    origin_turn_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    origin_response_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    task_key: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    expected_result: Mapped[str] = mapped_column(String(600), nullable=False)
    required_capabilities_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    owner_agent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    owner_principal_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    priority: Mapped[str | None] = mapped_column(String(12), nullable=True)
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    evidence_kind: Mapped[str | None] = mapped_column(String(24), nullable=True)
    evidence_ref_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    evidence_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    review_level: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class TaskAttentionReadRow(Base):
    """Current attention cue acknowledged by one Workspace principal."""
    __tablename__ = "task_attention_reads"
    __table_args__ = (ForeignKeyConstraint(["workspace_id", "task_id"],
        ["mission_tasks.workspace_id", "mission_tasks.id"], name="fk_attention_read_task_scope", ondelete="CASCADE"),)

    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    principal_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    cue: Mapped[str] = mapped_column(String(64), nullable=False)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TaskTagRow(Base):
    __tablename__ = "task_tags"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "task_id"], ["mission_tasks.workspace_id", "mission_tasks.id"],
                             name="fk_task_tag_scope", ondelete="CASCADE"),
        Index("ix_task_tags_workspace_tag", "workspace_id", "tag_key", "task_id"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tag_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    label: Mapped[str] = mapped_column(String(40), nullable=False)


class ProjectMissionLinkRow(Base):
    """A Project can group a Mission without changing its owner or execution state."""
    __tablename__ = "project_mission_links"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "project_id"], ["projects.workspace_id", "projects.id"],
                             name="fk_project_mission_project_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id"], ["missions.workspace_id", "missions.id"],
                             name="fk_project_mission_mission_scope"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    mission_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                  default=lambda: datetime.now(timezone.utc))


class ProjectTaskLinkRow(Base):
    """A Project can group a Task independently of its Mission and dependencies."""
    __tablename__ = "project_task_links"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "project_id"], ["projects.workspace_id", "projects.id"],
                             name="fk_project_task_project_scope"),
        ForeignKeyConstraint(["workspace_id", "task_id"], ["mission_tasks.workspace_id", "mission_tasks.id"],
                             name="fk_project_task_task_scope"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                  default=lambda: datetime.now(timezone.utc))


class ManualTaskGoalRow(Base):
    """A standalone Task contributes work toward one optional Workspace Goal."""
    __tablename__ = "manual_task_goals"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "task_id"], ["mission_tasks.workspace_id", "mission_tasks.id"],
                             name="fk_manual_goal_task_scope"),
        ForeignKeyConstraint(["workspace_id", "goal_id"], ["workspace_goals.workspace_id", "workspace_goals.id"],
                             name="fk_manual_goal_goal_scope"),
        Index("ix_manual_task_goals_goal", "workspace_id", "goal_id", "task_id"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    goal_id: Mapped[str] = mapped_column(String(36), nullable=False)


class ManualTaskDependencyRow(Base):
    """Prerequisite edges for the owner-reported standalone Task lifecycle."""
    __tablename__ = "manual_task_dependencies"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "task_id"], ["mission_tasks.workspace_id", "mission_tasks.id"],
                             name="fk_manual_dependency_task_scope"),
        ForeignKeyConstraint(["workspace_id", "prerequisite_id"], ["mission_tasks.workspace_id", "mission_tasks.id"],
                             name="fk_manual_dependency_prerequisite_scope"),
        CheckConstraint("task_id <> prerequisite_id", name="ck_manual_dependency_distinct"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    prerequisite_id: Mapped[str] = mapped_column(String(36), primary_key=True)


class MissionTaskWorkReportRow(Base):
    """Operator-submitted evidence of work, independent of Task execution and review."""
    __tablename__ = "mission_task_work_reports"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "mission_id", "task_id"],
                             ["mission_tasks.workspace_id", "mission_tasks.mission_id", "mission_tasks.id"],
                             name="fk_work_report_task_scope"),
        ForeignKeyConstraint(["workspace_id", "artifact_id"],
                             ["managed_artifacts.workspace_id", "managed_artifacts.id"],
                             name="fk_work_report_artifact_scope"),
        UniqueConstraint("task_id", "submitted_by", "request_key", name="uq_task_work_report_request"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    mission_id: Mapped[str] = mapped_column(String(36), nullable=False)
    task_id: Mapped[str] = mapped_column(String(36), nullable=False)
    submitted_by: Mapped[str] = mapped_column(String(64), nullable=False)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    plan_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    task_version: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    summary: Mapped[str] = mapped_column(String(1800), nullable=False)
    source_revision: Mapped[str | None] = mapped_column(String(64), nullable=True)
    artifact_id: Mapped[str] = mapped_column(String(36), nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class MissionTaskDependencyRow(Base):
    """Typed prerequisite graph, independent of reporting or consultation edges."""
    __tablename__ = "mission_task_dependencies"
    __table_args__ = (UniqueConstraint("task_id", "prerequisite_id",
                                      name="uq_task_prerequisite"),
                      ForeignKeyConstraint(["workspace_id", "mission_id", "task_id"],
                                           ["mission_tasks.workspace_id", "mission_tasks.mission_id",
                                            "mission_tasks.id"], name="fk_dependency_task_scope"),
                      ForeignKeyConstraint(["workspace_id", "mission_id", "prerequisite_id"],
                                           ["mission_tasks.workspace_id", "mission_tasks.mission_id",
                                            "mission_tasks.id"], name="fk_dependency_prerequisite_scope"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    mission_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    task_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    prerequisite_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)


class MissionTaskConsultationRow(Base):
    """Bounded advisory attempts per task, never an ownership transfer."""
    __tablename__ = "mission_task_consultations"
    __table_args__ = (
        UniqueConstraint("workspace_id", "mission_id", "task_id", "id", name="uq_consultation_task_scope"),
        ForeignKeyConstraint(
            ["workspace_id", "mission_id", "task_id", "delegation_return_id"],
            ["mission_task_delegation_returns.workspace_id",
             "mission_task_delegation_returns.mission_id",
             "mission_task_delegation_returns.parent_task_id",
             "mission_task_delegation_returns.collaboration_id"],
            name="fk_task_consultation_return_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "collaboration_id"],
                             ["collaboration_requests.workspace_id", "collaboration_requests.mission_id",
                              "collaboration_requests.id"], name="fk_task_consultation_request_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "task_id"],
                             ["mission_tasks.workspace_id", "mission_tasks.mission_id", "mission_tasks.id"],
                             name="fk_task_consultation_task_scope"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    task_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    collaboration_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    delegation_return_id: Mapped[str | None] = mapped_column(
        String(36), unique=True, nullable=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    mission_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="waiting", index=True)
    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    review_version: Mapped[int | None] = mapped_column(Integer)
    context_packet_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class MissionTaskEventRow(Base):
    """Append-only transition history; actor identity is not authenticated yet."""
    __tablename__ = "mission_task_events"
    __table_args__ = (ForeignKeyConstraint(["workspace_id", "task_id"],
                                           ["mission_tasks.workspace_id", "mission_tasks.id"],
                                           name="fk_task_event_task_scope"),
                      ForeignKeyConstraint(["workspace_id", "mission_id", "task_id"],
                                           ["mission_tasks.workspace_id", "mission_tasks.mission_id", "mission_tasks.id"],
                                           name="fk_task_event_mission_scope"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    mission_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    task_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    from_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_state: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    event_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    evidence_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_feedback: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ManualTaskProgressEventRow(Base):
    """Authenticated human progress report; not a verified execution receipt."""
    __tablename__ = "manual_task_progress_events"
    __table_args__ = (UniqueConstraint("workspace_id", "request_key", name="uq_manual_progress_request"),
                      ForeignKeyConstraint(["workspace_id", "task_id"],
                                           ["mission_tasks.workspace_id", "mission_tasks.id"],
                                           name="fk_manual_progress_task_scope"))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    task_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    actor_principal_id: Mapped[str] = mapped_column(String(64), nullable=False)
    request_key: Mapped[str] = mapped_column(String(36), nullable=False)
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str] = mapped_column(String(1000), nullable=False)
    from_state: Mapped[str] = mapped_column(String(32), nullable=False)
    to_state: Mapped[str] = mapped_column(String(32), nullable=False)
    task_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class TaskDispatchRow(Base):
    """One explicit, durable advisory dispatch intent per business Task.

    The dispatcher is DB-only and may enqueue an existing LangGraph advisory
    worker. This does not grant code tools, approve review, or release work.
    """
    __tablename__ = "mission_task_dispatches"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "mission_id", "task_id"],
                             ["mission_tasks.workspace_id", "mission_tasks.mission_id", "mission_tasks.id"],
                             name="fk_dispatch_task_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "task_id", "consultation_id"],
                             ["mission_task_consultations.workspace_id", "mission_task_consultations.mission_id",
                              "mission_task_consultations.task_id", "mission_task_consultations.id"],
                             name="fk_dispatch_consultation_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "contract_revision"],
                             ["mission_contract_revisions.workspace_id",
                              "mission_contract_revisions.mission_id",
                              "mission_contract_revisions.revision"],
                             name="fk_task_dispatch_contract_revision"),
        CheckConstraint("(contract_revision IS NULL AND contract_sha256 IS NULL) OR "
                        "(contract_revision IS NOT NULL AND contract_sha256 IS NOT NULL)",
                        name="ck_task_dispatch_contract_revision_pair"),
    )

    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    mission_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    expected_version: Mapped[int] = mapped_column(Integer, nullable=False)
    contract_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contract_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    owner_capabilities_json: Mapped[str] = mapped_column(Text, nullable=False)
    specialist_capabilities_json: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(String(24), default="queued", index=True, nullable=False)
    consultation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class TaskInteractionRow(Base):
    """Typed Task collaboration return-path; a request is not completed work."""
    __tablename__ = "mission_task_interactions"
    __table_args__ = (
        UniqueConstraint("workspace_id", "mission_id", "task_id", "child_task_id", "collaboration_id",
                         name="uq_task_interaction_return_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "collaboration_id"],
                             ["collaboration_requests.workspace_id", "collaboration_requests.mission_id",
                              "collaboration_requests.id"], name="fk_task_interaction_request_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "task_id"],
                             ["mission_tasks.workspace_id", "mission_tasks.mission_id",
                              "mission_tasks.id"], name="fk_task_interaction_parent_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "child_task_id"],
                             ["mission_tasks.workspace_id", "mission_tasks.mission_id",
                              "mission_tasks.id"], name="fk_task_interaction_child_scope"),
    )

    collaboration_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    mission_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    expected_owner_agent_id: Mapped[str] = mapped_column(String(36), nullable=False)
    state: Mapped[str] = mapped_column(String(24), nullable=False, default="waiting", index=True)
    child_task_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class TaskDelegationReturnRow(Base):
    """Immutable Task-level return receipt, never a QA or release approval."""

    __tablename__ = "mission_task_delegation_returns"
    __table_args__ = (UniqueConstraint(
        "workspace_id", "mission_id", "parent_task_id", "collaboration_id",
        name="uq_task_return_parent_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "parent_task_id", "child_task_id", "collaboration_id"],
                             ["mission_task_interactions.workspace_id", "mission_task_interactions.mission_id",
                              "mission_task_interactions.task_id", "mission_task_interactions.child_task_id",
                              "mission_task_interactions.collaboration_id"], name="fk_task_return_interaction_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "parent_task_id"],
                             ["mission_tasks.workspace_id", "mission_tasks.mission_id",
                              "mission_tasks.id"], name="fk_task_return_parent_task_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "child_task_id"],
                             ["mission_tasks.workspace_id", "mission_tasks.mission_id",
                              "mission_tasks.id"], name="fk_task_return_child_task_scope"),)

    collaboration_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mission_task_interactions.collaboration_id"), primary_key=True,
    )
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    mission_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    parent_task_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    child_task_id: Mapped[str] = mapped_column(String(36), nullable=False)
    child_owner_agent_id: Mapped[str] = mapped_column(String(36), nullable=False)
    child_review_version: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_ref_id: Mapped[str] = mapped_column(String(36), nullable=False)
    evidence_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    receipt_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False,
    )


class TaskDeliveryRow(Base):
    """Task-bound one-file AI patch lifecycle; static QA is never functional PASS."""
    __tablename__ = "mission_task_deliveries"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "mission_id", "task_id"],
                             ["mission_tasks.workspace_id", "mission_tasks.mission_id", "mission_tasks.id"],
                             name="fk_delivery_task_scope"),
        ForeignKeyConstraint(["workspace_id", "worktree_id"], ["git_worktrees.workspace_id", "git_worktrees.id"],
                             name="fk_delivery_worktree_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "worktree_id", "patch_id"],
                             ["mission_patch_drafts.workspace_id", "mission_patch_drafts.mission_id",
                              "mission_patch_drafts.worktree_id", "mission_patch_drafts.id"],
                             name="fk_delivery_patch_scope"),
        ForeignKeyConstraint(["workspace_id", "mission_id", "worktree_id", "execution_id"],
                             ["mission_executions.workspace_id", "mission_executions.mission_id",
                              "mission_executions.worktree_id", "mission_executions.id"],
                             name="fk_delivery_execution_scope"),
    )

    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    mission_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    plan_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    worktree_id: Mapped[str] = mapped_column(String(36), nullable=False)
    file_path: Mapped[str] = mapped_column(String(300), nullable=False)
    patch_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    owner_agent_id: Mapped[str] = mapped_column(String(36), nullable=False)
    owner_profile_version: Mapped[int] = mapped_column(Integer, nullable=False)
    execution_id: Mapped[str | None] = mapped_column(String(36), unique=True, nullable=True)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="proposal_queued", index=True)
    qa_evidence_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

# Register shared model metadata for API, workers and migration verification.
from agentic_company import ux_models  # noqa: E402,F401
from agentic_company import site_models  # noqa: E402,F401
from agentic_company import project_scope_models  # noqa: E402,F401
from agentic_company import external_operation_models  # noqa: E402,F401
from agentic_company import goal_schedule_models  # noqa: E402,F401
from agentic_company import mission_delivery_models  # noqa: E402,F401
from agentic_company import task_native_models  # noqa: E402,F401


class ArtifactRetentionEventRow(Base):
    """Immutable receipt of a private archive transition. No content or filenames."""
    __tablename__ = "artifact_retention_events"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "artifact_id"], ["managed_artifacts.workspace_id", "managed_artifacts.id"]),
        UniqueConstraint("workspace_id", "actor", "request_id", name="uq_artifact_retention_request"),
        CheckConstraint("generation > 0 AND action IN ('archive','restore')", name="ck_artifact_retention_event"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    artifact_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    generation: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    review_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    older_than_days: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
