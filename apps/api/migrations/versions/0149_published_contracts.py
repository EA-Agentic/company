"""Append-only workspace publications for model and MCP definitions."""
from alembic import op
import sqlalchemy as sa

revision = "0149_published_contracts"
down_revision = "0148_native_dependency_inputs"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "published_config_contracts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("resource_id", sa.String(36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("definition_json", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("author", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "kind", "resource_id", "version", name="uq_published_contract_version"),
        sa.CheckConstraint("kind IN ('model_contract', 'mcp_catalog') AND version >= 1", name="ck_contract_kind_version"),
    )


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM published_config_contracts")):
        raise RuntimeError("Preserve published contract history before downgrade")
    op.drop_table("published_config_contracts")
