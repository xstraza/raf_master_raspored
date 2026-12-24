"""change log subject and semester

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-24 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0010'
down_revision: Union[str, Sequence[str], None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Zapis nosi naziv izmenjenog podatka i semestar po godini i delu godine,
    # pa ostaje čitljiv i posle brisanja podatka ili novog uvoza.
    op.add_column('change_logs', sa.Column('subject', sa.String(length=255), nullable=True))
    op.add_column('change_logs', sa.Column('academic_year', sa.String(length=9), nullable=True))
    op.add_column('change_logs', sa.Column('term', sa.Enum('winter', 'summer', name='term', native_enum=False, length=20), nullable=True))
    op.create_index('ix_change_logs_semester', 'change_logs', ['academic_year', 'term'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_change_logs_semester', table_name='change_logs')
    op.drop_column('change_logs', 'term')
    op.drop_column('change_logs', 'academic_year')
    op.drop_column('change_logs', 'subject')
