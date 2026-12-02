"""embeddings_and_feedback_signals

Revision ID: 0004_embeddings_feedback
Revises: 0003_telegram_rls
Create Date: 2026-12-02 17:22:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_embeddings_feedback"
down_revision: Union[str, Sequence[str], None] = "0003_telegram_rls"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("news_articles", sa.Column("embedding", postgresql.ARRAY(sa.Float()), nullable=True))
    op.add_column(
        "user_feedback",
        sa.Column("signal_kind", sa.String(length=16), server_default="explicit", nullable=False),
    )
    op.add_column(
        "user_feedback",
        sa.Column("weight", sa.Float(), server_default="1.0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("user_feedback", "weight")
    op.drop_column("user_feedback", "signal_kind")
    op.drop_column("news_articles", "embedding")
