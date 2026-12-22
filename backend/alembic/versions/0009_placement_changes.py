"""placement changes

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-22 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0009'
down_revision: Union[str, Sequence[str], None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Otkazan termin pamti gde je bio, jer trajno pomeranje posle toga menja redovan termin te nedelje.
    op.add_column('occurrence_changes', sa.Column('original_start_slot', sa.Integer(), nullable=True))
    op.add_column('occurrence_changes', sa.Column('original_room_id', sa.Integer(), nullable=True))
    op.create_foreign_key(op.f('fk_occurrence_changes_original_room_id_rooms'), 'occurrence_changes', 'rooms', ['original_room_id'], ['id'])
    op.create_table('placement_changes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('class_session_id', sa.Integer(), nullable=False),
    sa.Column('week_start', sa.Date(), nullable=False),
    sa.Column('day', sa.Integer(), nullable=False),
    sa.Column('start_slot', sa.Integer(), nullable=False),
    sa.Column('room_id', sa.Integer(), nullable=False),
    sa.CheckConstraint('EXTRACT(ISODOW FROM week_start) = 1', name=op.f('ck_placement_changes_week_start_is_monday')),
    sa.CheckConstraint('day >= 0 AND day <= 6', name=op.f('ck_placement_changes_day_in_week')),
    sa.CheckConstraint('start_slot >= 0', name=op.f('ck_placement_changes_start_slot_non_negative')),
    sa.ForeignKeyConstraint(['class_session_id'], ['class_sessions.id'], name=op.f('fk_placement_changes_class_session_id_class_sessions'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['room_id'], ['rooms.id'], name=op.f('fk_placement_changes_room_id_rooms')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_placement_changes')),
    sa.UniqueConstraint('class_session_id', 'week_start', name=op.f('uq_placement_changes_class_session_id'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('placement_changes')
    op.drop_constraint(op.f('fk_occurrence_changes_original_room_id_rooms'), 'occurrence_changes', type_='foreignkey')
    op.drop_column('occurrence_changes', 'original_room_id')
    op.drop_column('occurrence_changes', 'original_start_slot')
