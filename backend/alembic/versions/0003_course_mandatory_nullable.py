"""course mandatory nullable

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09 17:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column('courses', 'mandatory', existing_type=sa.BOOLEAN(), nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("UPDATE courses SET mandatory = true WHERE mandatory IS NULL")
    op.alter_column('courses', 'mandatory', existing_type=sa.BOOLEAN(), nullable=False)
