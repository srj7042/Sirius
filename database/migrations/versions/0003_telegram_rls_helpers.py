"""telegram_rls_helpers

Revision ID: 0003_telegram_rls
Revises: 0002_enable_rls
Create Date: 2026-12-02 17:13:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0003_telegram_rls"
down_revision: Union[str, Sequence[str], None] = "0002_enable_rls"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION consume_telegram_link_token(p_token_hash TEXT)
        RETURNS UUID
        LANGUAGE plpgsql
        SECURITY DEFINER
        AS $$
        DECLARE
            v_user_id UUID;
        BEGIN
            UPDATE telegram_link_tokens
            SET used_at = NOW()
            WHERE token_hash = p_token_hash
              AND used_at IS NULL
              AND expires_at > NOW()
            RETURNING user_id INTO v_user_id;

            RETURN v_user_id;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION resolve_telegram_chat_user(p_chat_id TEXT)
        RETURNS UUID
        LANGUAGE plpgsql
        SECURITY DEFINER
        AS $$
        DECLARE
            v_user_id UUID;
        BEGIN
            SELECT user_id INTO v_user_id
            FROM telegram_connections
            WHERE telegram_chat_id = p_chat_id AND is_active = TRUE
            LIMIT 1;
            RETURN v_user_id;
        END;
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS consume_telegram_link_token(TEXT);")
    op.execute("DROP FUNCTION IF EXISTS resolve_telegram_chat_user(TEXT);")
