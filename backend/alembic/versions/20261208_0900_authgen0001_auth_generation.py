"""Revoke existing sessions when account credentials or activation change.

Revision ID: authgen0001
Revises: c6evt0001
Create Date: 2026-12-08 09:00:00
"""

import sqlalchemy as sa

from alembic import op

revision = "authgen0001"
down_revision = "c6evt0001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    for table in ("users", "auth_sessions"):
        op.add_column(
            table,
            sa.Column("auth_generation", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        )
    op.execute(
        """
        CREATE FUNCTION set_user_auth_generation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF (OLD.is_active AND NOT NEW.is_active)
               OR NEW.password_hash IS DISTINCT FROM OLD.password_hash THEN
                NEW.auth_generation := OLD.auth_generation + 1;
            ELSE
                NEW.auth_generation := OLD.auth_generation;
            END IF;
            RETURN NEW;
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER users_auth_generation "
        "BEFORE UPDATE OF is_active, password_hash, auth_generation ON users "
        "FOR EACH ROW EXECUTE FUNCTION set_user_auth_generation()"
    )


def downgrade():
    raise RuntimeError(
        "Auth generation cutover is irreversible: an older backend could accept revoked "
        "tokens. Rollback requires coordinated JWT secret rotation and session invalidation."
    )
