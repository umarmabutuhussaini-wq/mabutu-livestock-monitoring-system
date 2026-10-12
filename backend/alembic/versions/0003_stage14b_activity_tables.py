"""Add activity ingestion batches and raw hourly observation tables.

Revision ID: 0003_stage14b_activity_tables
Revises: 0002_stage13_alert_fields
Create Date: 2026-09-29

Creates:
1. activity_ingestion_batches: Tracks batch-level accounting, status, and dataset provenance.
2. livestock_activity_observations: Stores raw hourly sensor activity observations
   with strict provenance uniqueness, 1..24 hour check constraint, and nullable livestock_id.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_stage14b_activity_tables"
down_revision: Union[str, None] = "0002_stage13_alert_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create activity_ingestion_batches and livestock_activity_observations tables."""
    op.create_table(
        "activity_ingestion_batches",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("source_system", sa.String(length=80), nullable=False),
        sa.Column("source_dataset_version", sa.String(length=120), nullable=False),
        sa.Column("source_doi", sa.String(length=255), nullable=True),
        sa.Column("source_file_reference", sa.String(length=500), nullable=True),
        sa.Column("source_file_hash", sa.String(length=128), nullable=True),
        sa.Column("ingestion_schema_version", sa.String(length=40), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "processing", "completed", "failed", "cancelled", native_enum=True),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("total_source_rows", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("accepted_rows", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("rejected_rows", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("duplicate_rows", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_rows", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("validation_summary", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("total_source_rows >= 0", name="ck_activity_batch_total_rows_nonnegative"),
        sa.CheckConstraint("accepted_rows >= 0", name="ck_activity_batch_accepted_rows_nonnegative"),
        sa.CheckConstraint("rejected_rows >= 0", name="ck_activity_batch_rejected_rows_nonnegative"),
        sa.CheckConstraint("duplicate_rows >= 0", name="ck_activity_batch_duplicate_rows_nonnegative"),
        sa.CheckConstraint("error_rows >= 0", name="ck_activity_batch_error_rows_nonnegative"),
    )
    op.create_index("ix_activity_ingestion_batches_source_system", "activity_ingestion_batches", ["source_system"])
    op.create_index("ix_activity_ingestion_batches_source_dataset_version", "activity_ingestion_batches", ["source_dataset_version"])
    op.create_index("ix_activity_ingestion_batches_status", "activity_ingestion_batches", ["status"])

    op.create_table(
        "livestock_activity_observations",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("ingestion_batch_id", sa.BigInteger(), sa.ForeignKey("activity_ingestion_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_system", sa.String(length=80), nullable=False),
        sa.Column("source_dataset_version", sa.String(length=120), nullable=False),
        sa.Column("source_record_id", sa.String(length=255), nullable=True),
        sa.Column("source_cow_id", sa.String(length=100), nullable=False),
        sa.Column("livestock_id", sa.Integer(), sa.ForeignKey("livestock.id", ondelete="SET NULL"), nullable=True),
        sa.Column("observation_date", sa.Date(), nullable=False),
        sa.Column("observation_hour", sa.SmallInteger(), nullable=False),
        sa.Column("in_alleys", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("rest", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("eat", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("activity_level", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column(
            "quality_status",
            sa.Enum("accepted", "rejected", "duplicate_identical", "duplicate_conflicting", native_enum=True),
            server_default=sa.text("'accepted'"),
            nullable=False,
        ),
        sa.Column("rejection_reason", sa.String(length=500), nullable=True),
        sa.Column("received_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("source_timestamp", sa.DateTime(), nullable=True),
        sa.Column("schema_version", sa.String(length=40), nullable=False),
        sa.Column("raw_payload_hash", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.CheckConstraint("observation_hour BETWEEN 1 AND 24", name="ck_activity_observation_hour_1_24"),
        sa.UniqueConstraint(
            "source_system",
            "source_dataset_version",
            "source_cow_id",
            "observation_date",
            "observation_hour",
            "raw_payload_hash",
            name="uq_activity_logical_observation_payload",
        ),
    )
    op.create_index("ix_livestock_activity_obs_batch_id", "livestock_activity_observations", ["ingestion_batch_id"])
    op.create_index("ix_livestock_activity_obs_source_system", "livestock_activity_observations", ["source_system"])
    op.create_index("ix_livestock_activity_obs_dataset_ver", "livestock_activity_observations", ["source_dataset_version"])
    op.create_index("ix_livestock_activity_obs_source_cow_id", "livestock_activity_observations", ["source_cow_id"])
    op.create_index("ix_livestock_activity_obs_livestock_id", "livestock_activity_observations", ["livestock_id"])
    op.create_index("ix_livestock_activity_obs_obs_date", "livestock_activity_observations", ["observation_date"])
    op.create_index(
        "ix_activity_observation_animal_date",
        "livestock_activity_observations",
        ["source_system", "source_dataset_version", "source_cow_id", "observation_date"],
    )
    op.create_index(
        "ix_activity_observation_batch_hash",
        "livestock_activity_observations",
        ["ingestion_batch_id", "raw_payload_hash"],
    )


def downgrade() -> None:
    """Drop activity observation and batch tables."""
    op.drop_table("livestock_activity_observations")
    op.drop_table("activity_ingestion_batches")
