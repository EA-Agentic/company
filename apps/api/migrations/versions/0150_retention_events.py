"""Retain each archive and compensating restore decision."""
from alembic import op
import sqlalchemy as sa

revision = "0150_retention_events"
down_revision = "0149_published_contracts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "artifact_retention_events",
        sa.Column("workspace_id", sa.String(36), primary_key=True),
        sa.Column("artifact_id", sa.String(36), primary_key=True),
        sa.Column("generation", sa.Integer(), primary_key=True),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("review_sha256", sa.String(64), nullable=False),
        sa.Column("older_than_days", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id", "artifact_id"], ["managed_artifacts.workspace_id", "managed_artifacts.id"]),
        sa.UniqueConstraint("workspace_id", "actor", "request_id", name="uq_artifact_retention_request"),
        sa.CheckConstraint("generation > 0 AND action IN ('archive','restore')", name="ck_artifact_retention_event"),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM artifact_retention_events LIMIT 1")):
        raise RuntimeError("Retain artifact review history before downgrade")
    op.drop_table("artifact_retention_events")
