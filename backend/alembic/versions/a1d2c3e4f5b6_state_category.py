"""student_profiles.state_category_code (state reservation list, e.g. BR_EBC)

Revision ID: a1d2c3e4f5b6
Revises: cfbc03ff4ded
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a1d2c3e4f5b6"
down_revision: str | Sequence[str] | None = "cfbc03ff4ded"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("student_profiles", sa.Column("state_category_code", sa.String(length=20), nullable=True))
    op.create_foreign_key(op.f("fk_student_profiles_state_category_code_categories"), "student_profiles", "categories", ["state_category_code"], ["code"])


def downgrade() -> None:
    op.drop_constraint(op.f("fk_student_profiles_state_category_code_categories"), "student_profiles", type_="foreignkey")
    op.drop_column("student_profiles", "state_category_code")
