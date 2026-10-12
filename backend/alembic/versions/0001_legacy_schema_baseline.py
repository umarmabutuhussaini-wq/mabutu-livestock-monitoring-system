"""Legacy schema baseline.

Revision ID: 0001_legacy_schema_baseline
Revises:
Create Date: 2026-09-08

This revision is a metadata baseline for the existing database structure. It
is intentionally empty: the existing database must not be recreated or
modified automatically. Future migrations should be reviewed and applied only
against an explicit target database.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0001_legacy_schema_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Mark the reviewed legacy schema baseline without destructive DDL."""
    pass


def downgrade() -> None:
    """The baseline has no generated DDL and therefore nothing to remove."""
    pass
