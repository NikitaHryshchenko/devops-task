"""Add index on visits.visited_at.

Revision ID: 002
Revises: 001
Create Date: 2026-01-01 00:01:00
"""
from typing import Sequence, Union

from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS visits_visited_at_idx ON visits (visited_at)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS visits_visited_at_idx")
