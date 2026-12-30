"""Immutable Agent profile snapshots; live authority remains elsewhere."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from agentic_company.db import Base


class AgentProfileRevisionRow(Base):
    __tablename__ = "agent_profile_revisions"
    __table_args__ = (
        UniqueConstraint("workspace_id", "agent_id", "profile_version", name="uq_agent_profile_revision"),
        UniqueConstraint("workspace_id", "agent_id", "id", name="uq_agent_profile_revision_scope"),
        ForeignKeyConstraint(["workspace_id", "agent_id"],
                             ["organization_agents.workspace_id", "organization_agents.id"],
                             name="fk_agent_profile_revision_agent"),
        CheckConstraint("profile_version >= 1", name="ck_agent_profile_revision_version"),
        CheckConstraint("reason IN ('baseline', 'created', 'edited', 'template_created', 'template_upgrade')",
                        name="ck_agent_profile_revision_reason"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    agent_id: Mapped[str] = mapped_column(String(36), nullable=False)
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False)
    content_json: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str] = mapped_column(String(24), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                default=lambda: datetime.now(timezone.utc))


class WorkspaceConfigCommitRow(Base):
    """Immutable native configuration tree; not a runtime activation."""
    __tablename__ = "workspace_config_commits"
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_config_commit_scope"),
        UniqueConstraint("workspace_id", "commit_sha256", name="uq_config_commit_sha"),
        ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_config_commit_workspace"),
        ForeignKeyConstraint(["workspace_id", "parent_id"], ["workspace_config_commits.workspace_id", "workspace_config_commits.id"],
                             name="fk_config_commit_parent"),
        ForeignKeyConstraint(["workspace_id", "merge_parent_id"], ["workspace_config_commits.workspace_id", "workspace_config_commits.id"],
                             name="fk_config_commit_merge_parent"),
        CheckConstraint("merge_parent_id IS NULL OR (parent_id IS NOT NULL AND parent_id <> merge_parent_id)",
                        name="ck_config_commit_parents"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    parent_id: Mapped[str | None] = mapped_column(String(36))
    merge_parent_id: Mapped[str | None] = mapped_column(String(36))
    tree_json: Mapped[str] = mapped_column(Text, nullable=False)
    tree_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    commit_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    author: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                default=lambda: datetime.now(timezone.utc))


class WorkspaceConfigBranchRow(Base):
    __tablename__ = "workspace_config_branches"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_config_branch_workspace"),
        ForeignKeyConstraint(["workspace_id", "head_commit_id"], ["workspace_config_commits.workspace_id", "workspace_config_commits.id"],
                             name="fk_config_branch_head"),
        CheckConstraint("generation >= 1", name="ck_config_branch_generation"),
        CheckConstraint("(name = 'main' AND protected) OR (name <> 'main' AND NOT protected)",
                        name="ck_config_branch_protection"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(63), primary_key=True)
    head_commit_id: Mapped[str | None] = mapped_column(String(36))
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    protected: Mapped[bool] = mapped_column(nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                default=lambda: datetime.now(timezone.utc))


class WorkspaceConfigRefEventRow(Base):
    __tablename__ = "workspace_config_ref_events"
    __table_args__ = (
        UniqueConstraint("workspace_id", "request_id", name="uq_config_ref_request"),
        UniqueConstraint("workspace_id", "branch_name", "generation", name="uq_config_ref_generation"),
        ForeignKeyConstraint(["workspace_id", "branch_name"], ["workspace_config_branches.workspace_id", "workspace_config_branches.name"],
                             name="fk_config_ref_event_branch"),
        ForeignKeyConstraint(["workspace_id", "previous_commit_id"], ["workspace_config_commits.workspace_id", "workspace_config_commits.id"],
                             name="fk_config_ref_event_previous"),
        ForeignKeyConstraint(["workspace_id", "head_commit_id"], ["workspace_config_commits.workspace_id", "workspace_config_commits.id"],
                             name="fk_config_ref_event_head"),
        CheckConstraint("generation >= 1", name="ck_config_ref_event_generation"),
        CheckConstraint("kind IN ('initialize', 'branch', 'commit', 'merge')", name="ck_config_ref_event_kind"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    branch_name: Mapped[str] = mapped_column(String(63), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_commit_id: Mapped[str | None] = mapped_column(String(36))
    head_commit_id: Mapped[str | None] = mapped_column(String(36))
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    request_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                default=lambda: datetime.now(timezone.utc))


class WorkspaceConfigChangeRow(Base):
    """Exact immutable candidate binding with a small reviewed lifecycle."""
    __tablename__ = "workspace_config_changes"
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_config_change_scope"),
        UniqueConstraint("workspace_id", "request_id", name="uq_config_change_request"),
        ForeignKeyConstraint(["workspace_id", "source_name"], ["workspace_config_branches.workspace_id", "workspace_config_branches.name"],
                             name="fk_config_change_source"),
        ForeignKeyConstraint(["workspace_id", "target_name"], ["workspace_config_branches.workspace_id", "workspace_config_branches.name"],
                             name="fk_config_change_target"),
        ForeignKeyConstraint(["workspace_id", "source_head"], ["workspace_config_commits.workspace_id", "workspace_config_commits.id"],
                             name="fk_config_change_source_head"),
        ForeignKeyConstraint(["workspace_id", "target_head"], ["workspace_config_commits.workspace_id", "workspace_config_commits.id"],
                             name="fk_config_change_target_head"),
        ForeignKeyConstraint(["workspace_id", "base_commit_id"], ["workspace_config_commits.workspace_id", "workspace_config_commits.id"],
                             name="fk_config_change_base"),
        ForeignKeyConstraint(["workspace_id", "merge_commit_id"], ["workspace_config_commits.workspace_id", "workspace_config_commits.id"],
                             name="fk_config_change_merge"),
        CheckConstraint("source_name <> target_name", name="ck_config_change_branches"),
        CheckConstraint("version >= 1 AND source_generation >= 1 AND target_generation >= 1",
                        name="ck_config_change_versions"),
        CheckConstraint("state IN ('open', 'approved', 'changes_required', 'merged')", name="ck_config_change_state"),
        CheckConstraint("(state = 'merged' AND merge_commit_id IS NOT NULL) OR (state <> 'merged' AND merge_commit_id IS NULL)",
                        name="ck_config_change_result"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source_name: Mapped[str] = mapped_column(String(63), nullable=False)
    target_name: Mapped[str] = mapped_column(String(63), nullable=False)
    source_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    target_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    source_head: Mapped[str] = mapped_column(String(36), nullable=False)
    target_head: Mapped[str | None] = mapped_column(String(36))
    base_commit_id: Mapped[str | None] = mapped_column(String(36))
    preview_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    candidate_tree_json: Mapped[str] = mapped_column(Text, nullable=False)
    candidate_tree_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    request_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(24), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    merge_commit_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                default=lambda: datetime.now(timezone.utc))


class WorkspaceConfigReviewRow(Base):
    """One exact immutable decision; changed candidates need a new request."""
    __tablename__ = "workspace_config_reviews"
    __table_args__ = (
        UniqueConstraint("workspace_id", "request_id", name="uq_config_review_request"),
        ForeignKeyConstraint(["workspace_id", "change_id"], ["workspace_config_changes.workspace_id", "workspace_config_changes.id"],
                             name="fk_config_review_change"),
        CheckConstraint("decision IN ('accepted', 'changes_required')", name="ck_config_review_decision"),
        CheckConstraint("authority IN ('human_reviewer', 'local_confirmation')", name="ck_config_review_authority"),
    )
    change_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    reviewer: Mapped[str] = mapped_column(String(64), nullable=False)
    authority: Mapped[str] = mapped_column(String(24), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str] = mapped_column(String(1000), nullable=False)
    preview_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    candidate_tree_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    request_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                default=lambda: datetime.now(timezone.utc))


class WorkspaceConfigReleaseRow(Base):
    """Reviewed, immutable configuration artifact; not a deployment receipt."""
    __tablename__ = "workspace_config_releases"
    __table_args__ = (
        UniqueConstraint("workspace_id", "id", name="uq_config_release_scope"),
        UniqueConstraint("workspace_id", "tag", name="uq_config_release_tag"),
        UniqueConstraint("workspace_id", "request_id", name="uq_config_release_request"),
        ForeignKeyConstraint(["workspace_id", "commit_id"], ["workspace_config_commits.workspace_id", "workspace_config_commits.id"]),
        ForeignKeyConstraint(["workspace_id", "change_id"], ["workspace_config_changes.workspace_id", "workspace_config_changes.id"]),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    tag: Mapped[str] = mapped_column(String(80), nullable=False)
    commit_id: Mapped[str] = mapped_column(String(36), nullable=False)
    change_id: Mapped[str] = mapped_column(String(36), nullable=False)
    manifest_json: Mapped[str] = mapped_column(Text, nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    request_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class WorkspaceConfigChannelEventRow(Base):
    """Append-only CAS selection history for validation, never runtime activation."""
    __tablename__ = "workspace_config_channel_events"
    __table_args__ = (
        UniqueConstraint("workspace_id", "channel", "generation", name="uq_config_channel_generation"),
        UniqueConstraint("workspace_id", "request_id", name="uq_config_channel_request"),
        ForeignKeyConstraint(["workspace_id", "release_id"], ["workspace_config_releases.workspace_id", "workspace_config_releases.id"]),
        CheckConstraint("generation >= 1 AND channel IN ('sandbox', 'staging')", name="ck_config_channel_selection"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    release_id: Mapped[str] = mapped_column(String(36), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    request_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class NativeRunConfigurationPinRow(Base):
    """Admission-time provenance for new private native Runs."""
    __tablename__ = "native_run_configuration_pins"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "run_id"], ["model_runs.workspace_id", "model_runs.id"]),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    content_json: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class WorkspaceConfigActivationRow(Base):
    """Append-only receipt for a protected workspace runtime transition."""
    __tablename__ = "workspace_config_activations"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "release_id"],
                             ["workspace_config_releases.workspace_id", "workspace_config_releases.id"]),
        UniqueConstraint("workspace_id", "request_id", name="uq_config_activation_request"),
        CheckConstraint("generation >= 1", name="ck_config_activation_generation"),
    )
    workspace_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    generation: Mapped[int] = mapped_column(Integer, primary_key=True)
    release_id: Mapped[str] = mapped_column(String(36), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    request_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    preview_json: Mapped[str] = mapped_column(Text, nullable=False)
    preview_sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class PublishedContractRow(Base):
    """Explicitly shared, redacted configuration history, never runtime authority."""
    __tablename__ = "published_config_contracts"
    __table_args__ = (
        UniqueConstraint("workspace_id", "kind", "resource_id", "version", name="uq_published_contract_version"),
        ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        CheckConstraint("kind IN ('model_contract', 'mcp_catalog') AND version >= 1", name="ck_contract_kind_version"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(36), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    definition_json: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    author: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class ConfigCommentRow(Base):
    """Append-only discussion never contributes to authorization or model input."""
    __tablename__ = "workspace_config_comments"
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "change_id"], ["workspace_config_changes.workspace_id", "workspace_config_changes.id"], name="fk_config_comments_change"),
        ForeignKeyConstraint(["workspace_id", "task_id"], ["mission_tasks.workspace_id", "mission_tasks.id"], name="fk_config_comments_task"),
        UniqueConstraint("workspace_id", "author", "request_id", name="uq_config_comment_replay"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False)
    change_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    author: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    request_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    preview_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    candidate_tree_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    body: Mapped[str] = mapped_column(String(1000), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                default=lambda: datetime.now(timezone.utc))
