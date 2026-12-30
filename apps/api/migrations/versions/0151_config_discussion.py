"""Configuration discussion records."""
from alembic import op
import sqlalchemy as sa

revision = "0151_config_discussion"
down_revision = "0150_retention_events"
branch_labels = None
depends_on = None
TABLE = "workspace_config_comments"


def upgrade():
    op.create_table(
        TABLE,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("change_id", sa.String(36), nullable=False),
        sa.Column("task_id", sa.String(36), nullable=True),
        sa.Column("author", sa.String(64), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("request_sha256", sa.String(64), nullable=False),
        sa.Column("preview_sha256", sa.String(64), nullable=False),
        sa.Column("candidate_tree_sha256", sa.String(64), nullable=False),
        sa.Column("body", sa.String(1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "change_id"], ["workspace_config_changes.workspace_id", "workspace_config_changes.id"], name="fk_config_comments_change"),
        sa.ForeignKeyConstraint(["workspace_id", "task_id"], ["mission_tasks.workspace_id", "mission_tasks.id"], name="fk_config_comments_task"),
        sa.UniqueConstraint("workspace_id", "author", "request_id", name="uq_config_comment_replay"),
    )
    op.create_index("ix_workspace_config_comments_change_id", TABLE, ["change_id"])


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM workspace_config_comments LIMIT 1")):
        raise RuntimeError("Retain configuration discussion before downgrade")
    op.drop_table(TABLE)
