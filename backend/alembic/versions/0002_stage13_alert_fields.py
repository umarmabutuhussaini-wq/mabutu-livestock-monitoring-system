"""Add model-risk alert audit and lifecycle fields.

Revision ID: 0002_stage13_alert_fields
Revises: 0001_legacy_schema_baseline
Create Date: 2026-09-13

This migration is intentionally additive and does not alter or delete legacy
alert columns. It must be reviewed against the target MySQL schema before an
operator applies it. The application does not run migrations automatically.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_stage13_alert_fields"
down_revision: Union[str, None] = "0001_legacy_schema_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable audit fields and an active lifecycle default."""
    op.add_column("alerts", sa.Column("model_version", sa.String(length=80), nullable=True))
    op.add_column("alerts", sa.Column("risk_probability", sa.Numeric(precision=8, scale=7), nullable=True))
    op.add_column("alerts", sa.Column("risk_level", sa.String(length=20), nullable=True))
    op.add_column("alerts", sa.Column("target_definition", sa.Text(), nullable=True))
    op.add_column("alerts", sa.Column("recommendation", sa.Text(), nullable=True))
    op.add_column("alerts", sa.Column("explanation", sa.Text(), nullable=True))
    op.add_column("alerts", sa.Column("diagnosis_disclaimer", sa.Text(), nullable=True))
    op.add_column("alerts", sa.Column("reference_date", sa.Date(), nullable=True))
    op.add_column("alerts", sa.Column("status", sa.String(length=20), server_default=sa.text("'active'"), nullable=False))
    op.add_column("alerts", sa.Column("acknowledged_by", sa.Integer(), nullable=True))
    op.add_column("alerts", sa.Column("acknowledged_at", sa.DateTime(), nullable=True))
    op.add_column("alerts", sa.Column("dismissed_by", sa.Integer(), nullable=True))
    op.add_column("alerts", sa.Column("dismissed_at", sa.DateTime(), nullable=True))
    op.add_column("alerts", sa.Column("recommendation_policy_version", sa.String(length=40), nullable=True))
    op.create_index("ix_alerts_stage13_model_version", "alerts", ["model_version"])
    op.create_index("ix_alerts_stage13_risk_level", "alerts", ["risk_level"])
    op.create_index("ix_alerts_stage13_reference_date", "alerts", ["reference_date"])
    op.create_index("ix_alerts_stage13_status", "alerts", ["status"])


def downgrade() -> None:
    """Remove only the additive alert fields and indexes."""
    op.drop_index("ix_alerts_stage13_status", table_name="alerts")
    op.drop_index("ix_alerts_stage13_reference_date", table_name="alerts")
    op.drop_index("ix_alerts_stage13_risk_level", table_name="alerts")
    op.drop_index("ix_alerts_stage13_model_version", table_name="alerts")
    op.drop_column("alerts", "recommendation_policy_version")
    op.drop_column("alerts", "dismissed_at")
    op.drop_column("alerts", "dismissed_by")
    op.drop_column("alerts", "acknowledged_at")
    op.drop_column("alerts", "acknowledged_by")
    op.drop_column("alerts", "status")
    op.drop_column("alerts", "reference_date")
    op.drop_column("alerts", "diagnosis_disclaimer")
    op.drop_column("alerts", "explanation")
    op.drop_column("alerts", "recommendation")
    op.drop_column("alerts", "target_definition")
    op.drop_column("alerts", "risk_level")
    op.drop_column("alerts", "risk_probability")
    op.drop_column("alerts", "model_version")
