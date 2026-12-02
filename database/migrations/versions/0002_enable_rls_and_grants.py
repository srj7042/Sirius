"""enable_rls_and_grants

Revision ID: 0002_enable_rls
Revises: 4eed17f8eff4
Create Date: 2026-12-02 17:02:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0002_enable_rls"
down_revision: Union[str, Sequence[str], None] = "4eed17f8eff4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

USER_SCOPED_TABLES = [
    "user_preferences",
    "user_skills",
    "user_interests",
    "user_sessions",
    "projects",
    "project_technologies",
    "github_connections",
    "news_project_matches",
    "saved_articles",
    "user_feedback",
    "daily_briefings",
    "saved_repositories",
    "telegram_connections",
    "telegram_link_tokens",
    "notification_preferences",
    "notification_logs",
    "audit_logs",
]


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'sirius_app') THEN
                GRANT USAGE ON SCHEMA public TO sirius_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO sirius_app;
                ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO sirius_app;
            END IF;
        END
        $$;
        """
    )

    for table in USER_SCOPED_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {table}_user_isolation ON {table}
            USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
            WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);
            """
        )


def downgrade() -> None:
    for table in reversed(USER_SCOPED_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_user_isolation ON {table};")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
