"""semester dates

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22 20:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('semesters', sa.Column('start_date', sa.Date(), nullable=True))
    op.add_column('semesters', sa.Column('end_date', sa.Date(), nullable=True))
    op.create_check_constraint(
        op.f('ck_semesters_start_before_end'),
        'semesters',
        '(start_date IS NULL AND end_date IS NULL) OR (start_date IS NOT NULL AND end_date IS NOT NULL AND start_date <= end_date)',
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f('ck_semesters_start_before_end'), 'semesters', type_='check')
    op.drop_column('semesters', 'end_date')
    op.drop_column('semesters', 'start_date')
