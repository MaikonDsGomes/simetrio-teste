"""Allow full case-class text from source workbooks."""

import sqlalchemy as sa
from alembic import op

revision = "0002_run_item_case_class_text"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "run_items",
        "case_class",
        existing_type=sa.String(length=255),
        type_=sa.Text(),
        existing_nullable=False,
    )


def downgrade():
    op.alter_column(
        "run_items",
        "case_class",
        existing_type=sa.Text(),
        type_=sa.String(length=255),
        existing_nullable=False,
    )
