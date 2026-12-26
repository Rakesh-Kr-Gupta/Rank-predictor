"""merge the state-category and state-rule-book branches

Both branches started from the initial schema. Databases created from either branch upgrade cleanly
to this revision (the missing branch is applied first).

Revision ID: b7e8f9a0c1d2
Revises: a1d2c3e4f5b6, f6d506f94941
"""
from typing import Sequence, Union

revision: str = "b7e8f9a0c1d2"
down_revision: Union[str, Sequence[str], None] = ("a1d2c3e4f5b6", "f6d506f94941")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
