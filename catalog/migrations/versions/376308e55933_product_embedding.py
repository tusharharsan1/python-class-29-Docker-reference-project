"""product embedding

Revision ID: 376308e55933
Revises: 20327d029388
Create Date: 2026-11-25 18:08:51.767135

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '376308e55933'
down_revision: Union[str, Sequence[str], None] = '20327d029388'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("product", sa.Column("embedding", sa.Text()))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("product", "embedding")
