"""events

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-22 21:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('events',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('semester_id', sa.Integer(), nullable=False),
    sa.Column('room_id', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=255), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('start_slot', sa.Integer(), nullable=False),
    sa.Column('duration_slots', sa.Integer(), nullable=False),
    sa.CheckConstraint('duration_slots >= 1', name=op.f('ck_events_duration_slots_positive')),
    sa.CheckConstraint('start_slot >= 0', name=op.f('ck_events_start_slot_non_negative')),
    sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], name=op.f('fk_events_room_id_rooms')),
    sa.ForeignKeyConstraint(['semester_id'], ['semesters.id'], name=op.f('fk_events_semester_id_semesters'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_events'))
    )
    op.create_index(op.f('ix_events_semester_id_date'), 'events', ['semester_id', 'date'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_events_semester_id_date'), table_name='events')
    op.drop_table('events')
