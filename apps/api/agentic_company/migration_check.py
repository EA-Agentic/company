"""Verify that the database schema matches the current application models."""

from __future__ import annotations

from agentic_company.secrets import database_url as resolve_database_url

from sqlalchemy import MetaData, String, create_engine, inspect

from agentic_company.schema_metadata import metadata as packaged_metadata


def verify_bootstrap_columns(connection, metadata: MetaData) -> None:
    """Reject missing columns on existing tables before metadata bootstrap."""
    tables = inspect(connection).get_multi_columns(filter_names=list(metadata.tables))
    missing = []
    for (_, name), fields in tables.items():
        existing = {field["name"] for field in fields}
        missing.extend(f"{name}.{column}" for column in set(metadata.tables[name].columns.keys()) - existing)
    if missing:
        detail = ", ".join(sorted(missing))
        raise RuntimeError(
            f"Local PostgreSQL schema has missing columns in existing tables: {detail}. "
            "Metadata bootstrap cannot upgrade those tables. Preserve this database and see "
            "the Local schema drift procedure in docs/OPERATIONS.md."
        )


def verify_schema(engine, *, metadata: MetaData | None = None) -> int:
    inspector = inspect(engine)
    tables = (packaged_metadata if metadata is None else metadata).tables
    actual = set(inspector.get_table_names()) - {"alembic_version", "checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"}
    expected = set(tables)
    if actual != expected:
        raise RuntimeError("Database tables differ from packaged metadata")
    for name, table in tables.items():
        columns = {column["name"]: column for column in inspector.get_columns(name)}
        if set(columns) != set(table.columns.keys()):
            raise RuntimeError(f"Database columns differ from packaged metadata: {name}")
        for column in table.columns:
            if isinstance(column.type, String) and column.type.length is not None:
                actual_type = columns[column.name]["type"]
                if not isinstance(actual_type, String) or actual_type.length != column.type.length:
                    raise RuntimeError(f"Database column length differs from packaged metadata: {name}.{column.name}")
    return len(expected)


# Explicit scoped constraints of the published schema. Compare structural
# columns/targets, not generated constraint names or dialect-specific SQL.
SCOPE_FOREIGN_KEYS = (
    ("model_runs", ("workspace_id", "resume_from_run_id"), "model_runs", ("workspace_id", "id")),
    ("model_profiles", ("workspace_id", "connection_id"), "model_connections", ("workspace_id", "id")),
    ("published_config_contracts", ("workspace_id",), "workspaces", ("id",)),
    ("model_run_calls", ("workspace_id", "run_id"), "model_runs", ("workspace_id", "id")),
    ("mission_task_deliveries", ("workspace_id", "mission_id", "worktree_id", "patch_id"),
     "mission_patch_drafts", ("workspace_id", "mission_id", "worktree_id", "id")),
    ("artifact_retention_events", ("workspace_id", "artifact_id"), "managed_artifacts", ("workspace_id", "id")),
    ("model_budget_reservations", ("workspace_id", "run_id"), "model_runs", ("workspace_id", "id")),
    ("model_run_state_events", ("workspace_id", "run_id"), "model_runs", ("workspace_id", "id")),
    ("workbench_jobs", ("workspace_id", "run_id"), "model_runs", ("workspace_id", "id")),
    ("workbench_jobs", ("workspace_id", "grant_id"), "tool_grants", ("workspace_id", "id")),
    ("workbench_jobs", ("workspace_id", "artifact_id"), "managed_artifacts", ("workspace_id", "id")),
    ("workbench_jobs", ("workspace_id", "turn_id"), "conversation_turns", ("workspace_id", "id")),
    ("workbench_job_results", ("workspace_id", "job_id"), "workbench_jobs", ("workspace_id", "id")),
    ("interop_read_grants", ("workspace_id", "operation_id"), "interop_read_operations", ("workspace_id", "id")),
    ("interop_read_grants", ("workspace_id", "grant_id"), "tool_grants", ("workspace_id", "id")),
    ("interop_event_acks", ("workspace_id", "event_id"), "interop_event_outbox", ("workspace_id", "id")),
    ("native_eval_run_reviews", ("workspace_id", "run_id"), "native_eval_runs", ("workspace_id", "id")),
    ("knowledge_revisions", ("workspace_id", "artifact_id"), "managed_artifacts", ("workspace_id", "id")),
    ("workspace_config_commits", ("workspace_id", "parent_id"), "workspace_config_commits", ("workspace_id", "id")),
    ("workspace_config_commits", ("workspace_id", "merge_parent_id"), "workspace_config_commits", ("workspace_id", "id")),
    ("workspace_config_branches", ("workspace_id", "head_commit_id"), "workspace_config_commits", ("workspace_id", "id")),
    ("workspace_config_ref_events", ("workspace_id", "branch_name"), "workspace_config_branches", ("workspace_id", "name")),
    ("workspace_config_ref_events", ("workspace_id", "head_commit_id"), "workspace_config_commits", ("workspace_id", "id")),
    ("workspace_config_ref_events", ("workspace_id", "previous_commit_id"), "workspace_config_commits", ("workspace_id", "id")),
    ("workspace_config_releases", ("workspace_id", "commit_id"), "workspace_config_commits", ("workspace_id", "id")),
    ("workspace_config_releases", ("workspace_id", "change_id"), "workspace_config_changes", ("workspace_id", "id")),
    ("workspace_config_channel_events", ("workspace_id", "release_id"), "workspace_config_releases", ("workspace_id", "id")),
    ("workspace_config_activations", ("workspace_id", "release_id"), "workspace_config_releases", ("workspace_id", "id")),
    ("registry_skill_imports", ("workspace_id", "package_id"), "registry_skill_packages", ("workspace_id", "id")),
    ("registry_skill_imports", ("workspace_id", "slug", "revision_id"), "skill_revisions", ("workspace_id", "slug", "id")),
    ("identity_managed_memberships", ("workspace_id", "policy_version"), "identity_policy_revisions", ("workspace_id", "version")),
    ("routine_output_candidates", ("workspace_id", "run_id"), "routine_run_admissions", ("workspace_id", "run_id")),
    ("routine_output_candidates", ("workspace_id", "turn_id"), "routine_run_admissions", ("workspace_id", "turn_id")),
    ("routine_output_decisions", ("workspace_id", "occurrence_id"), "routine_output_candidates", ("workspace_id", "occurrence_id")),
    ("routine_output_decisions", ("workspace_id", "artifact_id"), "managed_artifacts", ("workspace_id", "id")),
    ("mission_task_document_returns", ("workspace_id", "mission_id", "parent_task_id", "child_task_id", "collaboration_id"),
     "mission_task_interactions", ("workspace_id", "mission_id", "task_id", "child_task_id", "collaboration_id")),
    ("mission_task_document_returns", ("workspace_id", "output_id", "review_version"),
     "mission_document_reviews", ("workspace_id", "output_id", "review_version")),
    ("mission_task_native_admissions", ("workspace_id", "mission_id", "task_id"),
     "mission_tasks", ("workspace_id", "mission_id", "id")),
    ("mission_task_native_admissions", ("workspace_id", "mission_id", "contract_revision"),
     "mission_contract_revisions", ("workspace_id", "mission_id", "revision")),
    ("mission_task_native_admissions", ("workspace_id", "run_id"), "model_runs", ("workspace_id", "id")),
    ("mission_task_native_admissions", ("workspace_id", "turn_id"), "conversation_turns", ("workspace_id", "id")),
    ("mission_task_native_admissions", ("workspace_id", "conversation_id"), "conversations", ("workspace_id", "id")),
    ("mission_task_native_admissions", ("workspace_id", "mission_id", "parent_task_id", "task_id", "collaboration_id"),
     "mission_task_interactions", ("workspace_id", "mission_id", "task_id", "child_task_id", "collaboration_id")),
)
SCOPE_UNIQUES = (
    ("model_runs", ("workspace_id", "request_key")),
    ("model_profiles", ("workspace_id", "request_key")),
    ("model_run_calls", ("run_id", "sequence")),
    ("artifact_retention_events", ("workspace_id", "artifact_id", "generation")),
    ("artifact_retention_events", ("workspace_id", "actor", "request_id")),
    ("published_config_contracts", ("workspace_id", "kind", "resource_id", "version")),
    ("model_run_state_events", ("run_id", "run_version")),
    ("model_budget_reservations", ("workspace_id", "run_id")),
    ("workspace_config_commits", ("workspace_id", "commit_sha256")),
    ("workspace_config_ref_events", ("workspace_id", "branch_name", "generation")),
    ("workspace_config_releases", ("workspace_id", "tag")),
    ("workspace_config_channel_events", ("workspace_id", "channel", "generation")),
    ("registry_skill_packages", ("workspace_id", "archive_sha256")),
    ("registry_skill_imports", ("workspace_id", "slug", "revision_id")),
    ("mission_task_document_returns", ("workspace_id", "collaboration_id", "generation")),
    ("mission_task_document_returns", ("workspace_id", "request_key")),
    ("mission_task_native_admissions", ("workspace_id", "task_id", "task_attempt")),
    ("mission_task_native_admissions", ("workspace_id", "request_key")),
    ("mission_task_native_admissions", ("workspace_id", "turn_id")),
    ("mission_task_native_admissions", ("workspace_id", "conversation_id")),
)
SCOPE_INDEXES = (
    ("model_run_state_events", ("workspace_id", "run_id", "id")),
    ("workspace_config_commits", ("workspace_id",)),
    ("registry_skill_packages", ("workspace_id",)),
    ("identity_managed_memberships", ("principal_id", "expires_at")),
)
REQUIRED_NONNULL = (
    ("published_config_contracts", ("workspace_id", "kind", "resource_id", "version", "definition_json",
                                    "content_sha256", "author", "created_at")),
    ("artifact_retention_events", ("workspace_id", "artifact_id", "generation", "actor", "request_id",
                                   "action", "content_sha256", "review_sha256", "older_than_days", "created_at")),
    ("model_run_state_events", ("workspace_id", "run_id", "run_version", "state", "created_at")),
    ("model_budget_reservations", ("workspace_id", "run_id", "state", "reserved_microusd")),
    ("workspace_config_branches", ("workspace_id", "generation", "protected")),
    ("registry_skill_packages", ("workspace_id", "archive_sha256", "manifest_sha256", "package_format")),
    ("registry_skill_imports", ("workspace_id", "package_id", "revision_id")),
)


def verify_critical_scope_constraints(connection) -> int:
    """Fail closed on the explicitly supported current PostgreSQL schema."""
    if connection.dialect.name != "postgresql":
        raise RuntimeError("Scope constraint inspection requires PostgreSQL")
    inspector = inspect(connection)
    checked = 0
    for table, columns, target, target_columns in SCOPE_FOREIGN_KEYS:
        actual = {(tuple(fk["constrained_columns"]), fk["referred_table"],
                   tuple(fk["referred_columns"])) for fk in inspector.get_foreign_keys(table)
                  if fk.get("referred_schema") in (None, inspector.default_schema_name)
                  and not (fk.get("options") or {}).get("postgresql_not_valid")}
        if (columns, target, target_columns) not in actual:
            raise RuntimeError(f"Missing critical scoped foreign key: {table}")
        checked += 1
    for table, columns in SCOPE_UNIQUES:
        actual = {frozenset(key["column_names"]) for key in inspector.get_unique_constraints(table)}
        actual.add(frozenset(inspector.get_pk_constraint(table)["constrained_columns"]))
        if frozenset(columns) not in actual:
            raise RuntimeError(f"Missing critical scoped uniqueness: {table}")
        checked += 1
    for table, columns in SCOPE_INDEXES:
        actual = {tuple(index["column_names"]) for index in inspector.get_indexes(table)
                  if (index.get("dialect_options") or {}).get("postgresql_where") is None}
        if columns not in actual:
            raise RuntimeError(f"Missing critical scope index: {table}")
        checked += 1
    for table, required in REQUIRED_NONNULL:
        actual = {column["name"] for column in inspector.get_columns(table) if not column["nullable"]}
        if not set(required).issubset(actual):
            raise RuntimeError(f"Missing critical non-null columns: {table}")
        checked += len(required)
    return checked


def main() -> None:
    engine = create_engine(resolve_database_url(), pool_pre_ping=True)
    try:
        print(f"Schema matches application metadata: {verify_schema(engine)} tables")
    finally:
        engine.dispose()

if __name__ == "__main__":
    main()
