"""Make username equality ASCII case-insensitive, independent of database locale.

Revision ID: authname0001
Revises: authgen0001
Create Date: 2026-12-08 10:00:00
"""

from alembic.util import CommandError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from alembic import op

revision = "authname0001"
down_revision = "authgen0001"
branch_labels = None
depends_on = None

_ASCII_KEY = """translate(username COLLATE "C", 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')"""
_LEGACY_KEY = "lower(username)"
_ASCII_INDEX = "uq_users_username_ascii_key"
_LEGACY_INDEX = "uq_users_username_lower"


def _replace_index(expression: str, new_index: str, old_index: str, conflict: str) -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    # Block competing writes from the precheck and avoid a lock upgrade at DROP INDEX.
    op.execute("LOCK TABLE users IN ACCESS EXCLUSIVE MODE")
    try:
        # The guard also executes when an operator applies offline SQL to the database.
        op.execute(f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM users GROUP BY {expression} HAVING count(*) > 1) THEN
                    RAISE unique_violation USING MESSAGE = '{conflict}';
                END IF;
            END;
            $$
        """)
    except IntegrityError:
        raise CommandError(conflict) from None
    op.create_index(new_index, "users", [text(expression)], unique=True)
    op.drop_index(old_index, table_name="users")


def upgrade() -> None:
    _replace_index(
        _ASCII_KEY, _ASCII_INDEX, _LEGACY_INDEX,
        "Username upgrade blocked: resolve ASCII-key collisions before retrying.",
    )


def downgrade() -> None:
    _replace_index(
        _LEGACY_KEY, _LEGACY_INDEX, _ASCII_INDEX,
        "Username downgrade blocked: resolve legacy lower(username) collisions before retrying.",
    )
