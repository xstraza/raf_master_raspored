"""non teaching periods

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('non_teaching_periods',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('semester_id', sa.Integer(), nullable=False),
    sa.Column('from_date', sa.Date(), nullable=False),
    sa.Column('to_date', sa.Date(), nullable=False),
    sa.Column('label', sa.String(length=255), nullable=False),
    sa.CheckConstraint('from_date <= to_date', name=op.f('ck_non_teaching_periods_from_before_to')),
    sa.ForeignKeyConstraint(['semester_id'], ['semesters.id'], name=op.f('fk_non_teaching_periods_semester_id_semesters'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_non_teaching_periods'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('non_teaching_periods')
