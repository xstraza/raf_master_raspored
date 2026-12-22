"""occurrence changes

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-22 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0007'
down_revision: Union[str, Sequence[str], None] = '0006'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('occurrence_changes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('class_session_id', sa.Integer(), nullable=False),
    sa.Column('week_start', sa.Date(), nullable=False),
    sa.Column('original_date', sa.Date(), nullable=False),
    sa.Column('reason', sa.String(length=255), nullable=True),
    sa.Column('new_date', sa.Date(), nullable=True),
    sa.Column('new_start_slot', sa.Integer(), nullable=True),
    sa.Column('new_room_id', sa.Integer(), nullable=True),
    sa.CheckConstraint('(new_date IS NULL AND new_start_slot IS NULL AND new_room_id IS NULL) OR (new_date IS NOT NULL AND new_start_slot IS NOT NULL AND new_room_id IS NOT NULL)', name=op.f('ck_occurrence_changes_makeup_is_whole')),
    sa.CheckConstraint('EXTRACT(ISODOW FROM week_start) = 1', name=op.f('ck_occurrence_changes_week_start_is_monday')),
    sa.CheckConstraint('new_start_slot >= 0', name=op.f('ck_occurrence_changes_new_start_slot_non_negative')),
    sa.ForeignKeyConstraint(['class_session_id'], ['class_sessions.id'], name=op.f('fk_occurrence_changes_class_session_id_class_sessions'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['new_room_id'], ['rooms.id'], name=op.f('fk_occurrence_changes_new_room_id_rooms')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_occurrence_changes')),
    sa.UniqueConstraint('class_session_id', 'week_start', name=op.f('uq_occurrence_changes_class_session_id'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('occurrence_changes')
