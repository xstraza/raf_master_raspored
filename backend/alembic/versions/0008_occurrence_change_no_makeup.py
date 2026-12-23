"""occurrence change no makeup

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-22 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('occurrence_changes', sa.Column('no_makeup', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.create_check_constraint(op.f('ck_occurrence_changes_no_makeup_has_no_makeup'), 'occurrence_changes', 'NOT no_makeup OR new_date IS NULL')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f('ck_occurrence_changes_no_makeup_has_no_makeup'), 'occurrence_changes', type_='check')
    op.drop_column('occurrence_changes', 'no_makeup')
