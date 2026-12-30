from collections.abc import Iterator
from subprocess import CalledProcessError

import pytest
from c6_helpers import alembic_process, disposable_engine, second_database
from psycopg.errors import UniqueViolation
from sqlalchemy import Connection, Engine, bindparam, func, select, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlmodel import col

from app.core.username import username_key_sql
from app.models import User

_LEGACY_INDEX = "uq_users_username_lower"
_ASCII_INDEX = "uq_users_username_ascii_key"
_ASCII_SQL = """translate(username COLLATE "C", 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')"""


@pytest.fixture
def legacy_database(engine: Engine) -> Iterator[Engine]:
    with second_database(engine, turkish_icu=True) as url:
        alembic_process(url, "upgrade", "authgen0001")
        database = disposable_engine(url)
        try:
            yield database
        finally:
            database.dispose()


def _insert_user(connection: Connection, user_id: int, username: str, *, active: bool = True) -> None:
    connection.execute(
        text("""
            INSERT INTO users (id, username, is_active, password_hash, full_name, role, position, shift)
            VALUES (:id, :username, :active, 'synthetic-hash', 'Synthetic', 'viewer', 'Operator', 'Shift 1')
        """),
        {"id": user_id, "username": username, "active": active},
    )


def _assert_duplicate(connection: Connection, user_id: int, username: str, index: str) -> None:
    with pytest.raises(IntegrityError) as exc, connection.begin_nested():
        _insert_user(connection, user_id, username)
    violation = exc.value.orig
    assert isinstance(violation, UniqueViolation)
    assert violation.diag.constraint_name == index


def test_legacy_username_conflict_inventory(legacy_database: Engine) -> None:
    with legacy_database.begin() as connection:
        version, provider, locale, legacy_equal, target_equal = connection.exec_driver_sql("""
            SELECT current_setting('server_version_num')::int, datlocprovider, daticulocale,
                   lower('I') = lower('i'),
                   translate('I' COLLATE "C", 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz') = 'i'
            FROM pg_database WHERE datname = current_database()
        """).one()
        assert 160000 <= version < 170000
        assert (provider, locale, legacy_equal, target_equal) == ("i", "tr-TR", False, True)
        _insert_user(connection, 101, "I")
        _insert_user(connection, 102, "i", active=False)
        _assert_duplicate(connection, 103, "ı", "uq_users_username_lower")
        groups = connection.exec_driver_sql(f"""
            SELECT array_agg(id ORDER BY id) AS user_ids
            FROM users
            GROUP BY {_ASCII_SQL}
            HAVING count(*) > 1
        """).scalars().all()
        assert groups == [[101, 102]]
        assert connection.exec_driver_sql("SELECT id FROM users WHERE NOT is_active").scalar_one() == 102
        print(f"PG {version}; ICU {locale}; legacy equality={legacy_equal}; target equality={target_equal}; collision IDs={groups}")


def _add_session(connection: Connection, user_id: int) -> None:
    connection.execute(
        text("UPDATE users SET password_hash = 'changed-synthetic-hash' WHERE id = :id"),
        {"id": user_id},
    )
    connection.execute(
        text("""
            INSERT INTO auth_sessions (id, user_id, auth_generation, expires_at)
            SELECT '00000000-0000-0000-0000-000000000001', id, auth_generation, now() + interval '8 hours'
            FROM users WHERE id = :id
        """),
        {"id": user_id},
    )
    connection.exec_driver_sql("""
        INSERT INTO refresh_tokens (user_id, session_id, jti, expires_at)
        SELECT user_id, id, '00000000-0000-0000-0000-000000000002', expires_at
        FROM auth_sessions
    """)
    assert connection.exec_driver_sql("SELECT auth_generation FROM auth_sessions").scalar_one() == 1


def _auth_state(connection: Connection):
    return connection.exec_driver_sql("""
        SELECT (SELECT jsonb_agg(to_jsonb(u) ORDER BY u.id) FROM users AS u),
               (SELECT jsonb_agg(to_jsonb(s) ORDER BY s.id) FROM auth_sessions AS s),
               (SELECT jsonb_agg(to_jsonb(r) ORDER BY r.id) FROM refresh_tokens AS r),
               (SELECT pg_get_triggerdef(oid) FROM pg_trigger
                WHERE tgrelid = 'users'::regclass AND tgname = 'users_auth_generation')
    """).one()


def _assert_schema(connection: Connection, revision: str, index: str) -> None:
    assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == revision
    indexes = connection.exec_driver_sql("""
        SELECT indexrelid::regclass::text, indisunique, indisvalid
        FROM pg_index
        WHERE indrelid = 'users'::regclass
          AND indexrelid::regclass::text IN ('uq_users_username_lower', 'uq_users_username_ascii_key')
    """).all()
    assert indexes == [(index, True, True)]


def _assert_refused(database: Engine, action: str, revision: str, *private_values: str) -> None:
    with pytest.raises(CalledProcessError) as exc:
        alembic_process(database.url, action, revision)
    diagnostic = exc.value.stdout + exc.value.stderr
    assert f"Username {action} blocked" in diagnostic
    assert all(value not in diagnostic for value in private_values)


def _preflight_alias_inventory(connection: Connection) -> None:
    # Mirror the request bindings, not the database's normalization of a supplied alias.
    pairs = []
    for alias in ("\t i ", "é", "\tspaced\u00a0"):
        legacy_id = connection.execute(
            text("SELECT id FROM users WHERE lower(username) = :key"),
            {"key": alias.strip().lower()},
        ).scalar_one_or_none()
        target_id = connection.execute(
            text(f"SELECT id FROM users WHERE {_ASCII_SQL} = :key"),
            {"key": alias.strip().translate(str.maketrans(
                "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"
            ))},
        ).scalar_one_or_none()
        pairs.append((legacy_id, target_id))
    whitespace_ids = [
        user_id for user_id, username in connection.exec_driver_sql(
            "SELECT id, username FROM users ORDER BY id"
        ) if username != username.strip()
    ]
    assert pairs == [(103, 101), (104, None), (None, None)]
    assert whitespace_ids == [105]
    print(f"Alias targets (legacy ID, target ID)={pairs}; stored edge whitespace IDs={whitespace_ids}")


def test_username_upgrade_and_compatible_rollback_preserve_auth_state(legacy_database: Engine) -> None:
    with legacy_database.begin() as connection:
        _insert_user(connection, 101, "I")
        _insert_user(connection, 103, "İ", active=False)
        _insert_user(connection, 104, "É", active=False)
        _insert_user(connection, 105, "\tspaced\u00a0")
        _add_session(connection, 101)
    with legacy_database.connect() as connection:
        connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        _preflight_alias_inventory(connection)
        original = _auth_state(connection)

    alembic_process(legacy_database.url, "upgrade", "authname0001")
    with legacy_database.begin() as connection:
        _assert_schema(connection, "authname0001", _ASCII_INDEX)
        key_collation = connection.scalar(
            select(func.pg_collation_for(username_key_sql(col(User.username)))).where(col(User.id) == 101)
        )
        assert key_collation == '"C"'
        index_collation = connection.exec_driver_sql("""
            SELECT c.collname, c.collisdeterministic
            FROM pg_index AS i
            JOIN pg_collation AS c ON c.oid = i.indcollation[0]
            WHERE i.indexrelid = 'uq_users_username_ascii_key'::regclass
        """).one()
        assert index_collation == ("C", True)
        assert _auth_state(connection) == original
        _assert_duplicate(connection, 106, "i", _ASCII_INDEX)
        with connection.begin_nested() as inserts:
            _insert_user(connection, 106, "é")
            _insert_user(connection, 107, "spaced")
            inserts.rollback()
        connection.exec_driver_sql("SET LOCAL enable_seqscan = off")
        lookup = select(User).where(username_key_sql(col(User.username)) == bindparam("key"))
        compiled = lookup.compile(dialect=postgresql.dialect(paramstyle="numeric_dollar"))
        plan = connection.exec_driver_sql(f"EXPLAIN (GENERIC_PLAN, FORMAT JSON) {compiled}").scalar_one()
        assert plan[0]["Plan"]["Index Name"] == _ASCII_INDEX

    alembic_process(legacy_database.url, "downgrade", "authgen0001")
    with legacy_database.begin() as connection:
        _assert_schema(connection, "authgen0001", _LEGACY_INDEX)
        assert _auth_state(connection) == original
        _assert_duplicate(connection, 106, "ı", _LEGACY_INDEX)


def test_username_upgrade_refuses_conflicts_without_state_change(legacy_database: Engine) -> None:
    upper, lower = "synthetic-private-I", "synthetic-private-i"
    with legacy_database.begin() as connection:
        _insert_user(connection, 101, upper)
        _insert_user(connection, 102, lower, active=False)
        _add_session(connection, 101)
        original = _auth_state(connection)

    _assert_refused(legacy_database, "upgrade", "authname0001", upper, lower, "changed-synthetic-hash")
    with legacy_database.begin() as connection:
        _assert_schema(connection, "authgen0001", _LEGACY_INDEX)
        assert _auth_state(connection) == original
        _assert_duplicate(connection, 103, "synthetic-private-ı", _LEGACY_INDEX)


def test_username_rollback_refuses_conflicts_without_state_change(legacy_database: Engine) -> None:
    upper, lower = "synthetic-private-É", "synthetic-private-é"
    with legacy_database.begin() as connection:
        _insert_user(connection, 101, upper)
        _add_session(connection, 101)
    alembic_process(legacy_database.url, "upgrade", "authname0001")
    with legacy_database.begin() as connection:
        _insert_user(connection, 102, lower, active=False)
        original = _auth_state(connection)

    _assert_refused(legacy_database, "downgrade", "authgen0001", upper, lower, "changed-synthetic-hash")
    with legacy_database.begin() as connection:
        _assert_schema(connection, "authname0001", _ASCII_INDEX)
        assert _auth_state(connection) == original
        _assert_duplicate(connection, 103, "SYNTHETIC-PRIVATE-é", _ASCII_INDEX)
