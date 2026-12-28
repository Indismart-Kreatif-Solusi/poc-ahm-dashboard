"""C6: committed notification triggers and the append-only writer grant."""

import pytest
from c6_helpers import (
    CHANNEL,
    alembic_process,
    committed,
    disposable_engine,
    listener,
    master_rows,
    second_database,
    writer_role,
)
from sqlalchemy import create_engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

WRITER_INSERT = (
    "INSERT INTO detections "
    "(kind, detected_at, zone_id, camera_id, direction) "
    "VALUES ('people_flow', now(), %(zone_id)s, %(camera_id)s, 'IN')"
)
WRITER_BATCH = (
    "INSERT INTO detections "
    "(kind, detected_at, zone_id, camera_id, direction) "
    "VALUES ('people_flow', now(), %(zone_id)s, %(camera_id)s, 'IN'), "
    "('people_flow', now(), %(zone_id)s, %(camera_id)s, 'OUT')"
)
WRITER_INSERT_WITH_ID = (
    "INSERT INTO detections "
    "(id, kind, detected_at, zone_id, camera_id, direction) "
    "VALUES (999999, 'people_flow', now(), %(zone_id)s, %(camera_id)s, 'IN')"
)

# tgtype: row-level bit = 1, AFTER = no BEFORE/INSTEAD bits, so statement-level
# AFTER INSERT/DELETE/UPDATE are exactly 4/8/16. Columns are sorted by attnum.
EXPECTED_TRIGGERS = {
    "c6_detections_insert_notify": (4, []),
    "c6_cameras_insert_notify": (4, []),
    "c6_cameras_delete_notify": (8, []),
    "c6_cameras_update_notify": (16, ["is_active", "is_online", "name", "zone_id"]),
    "c6_zones_update_notify": (16, ["is_active", "name"]),
    "c6_zones_delete_notify": (8, []),
}


def _is_signal(note, payload: str = "") -> bool:
    return note is not None and note.channel == CHANNEL and note.payload == payload


def _mutate(engine, listen, sql, params=None) -> None:
    with committed(engine) as connection:
        if params is None:
            connection.exec_driver_sql(sql)
        else:
            connection.exec_driver_sql(sql, params)
        connection.commit()
        assert _is_signal(listen.wait()), f"expected one signal after: {sql}"
        connection.exec_driver_sql(
            "SELECT pg_notify(%s, 'mutation-barrier')", (CHANNEL,)
        )
        connection.commit()
    assert _is_signal(listen.wait(), "mutation-barrier"), (
        f"expected exactly one signal for: {sql}"
    )


def test_triggers_are_statement_level_with_exact_columns(engine):
    """A single empty NOTIFY is coalesced per transaction, so assert the catalog."""
    with committed(engine) as connection:
        rows = connection.exec_driver_sql(
            "SELECT t.tgname, t.tgtype, "
            "ARRAY(SELECT a.attname FROM pg_attribute a "
            "WHERE a.attrelid = t.tgrelid "
            "AND a.attnum = ANY(t.tgattr::int2[]) ORDER BY a.attnum) "
            "FROM pg_trigger t "
            "WHERE NOT t.tgisinternal AND t.tgname LIKE 'c6_%%'"
        ).all()
        security_definer = connection.exec_driver_sql(
            "SELECT bool_or(prosecdef) FROM pg_proc "
            "WHERE proname IN ('c6_notify_event_counts', 'c6_notify_detection_zones')"
        ).scalar_one()
    installed = {name: (tgtype, sorted(columns)) for name, tgtype, columns in rows}
    assert installed == EXPECTED_TRIGGERS
    assert security_definer is False


def test_worker_batch_notifies_after_commit_only(engine):
    with master_rows(engine) as master, listener(engine) as listen:
        with committed(engine) as writer:
            writer.exec_driver_sql(WRITER_BATCH, master.params)
            # Still inside the transaction: PostgreSQL has not notified yet.
            assert listen.wait(0.5) is None
            writer.commit()
        assert _is_signal(listen.wait(2), str(master.zone_id))
        assert listen.wait(0.2) is None

        with committed(engine) as writer:
            writer.exec_driver_sql(WRITER_INSERT, master.params)
            writer.rollback()
        assert listen.wait(0.5) is None


def test_detection_batch_notifies_each_distinct_zone(engine):
    with master_rows(engine) as master, listener(engine) as listen:
        other_zone = master.add_zone()
        with committed(engine) as writer:
            writer.exec_driver_sql(
                "INSERT INTO detections "
                "(kind, detected_at, zone_id, camera_id, direction) "
                "VALUES ('people_flow', now(), %(zone_id)s, %(camera_id)s, 'IN'), "
                "('people_flow', now(), %(other_zone)s, %(camera_id)s, 'IN')",
                {**master.params, "other_zone": other_zone},
            )
            writer.commit()

        note = listen.wait(2)
        assert note is not None and note.channel == CHANNEL
        assert set(note.payload.split(",")) == {
            str(master.zone_id),
            str(other_zone),
        }
        assert listen.wait(0.2) is None


def test_master_changes_notify(engine):
    with master_rows(engine) as master:
        other_zone = master.add_zone()
        with listener(engine) as listen:
            _mutate(
                engine,
                listen,
                "INSERT INTO cameras (zone_id, code, name, stream_url, is_online) "
                "VALUES (%(zone_id)s, 'CAM-INS', 'Kamera Insert', "
                "'rtsp://camera.local/ins', false)",
                master.params,
            )
            _mutate(engine, listen, "DELETE FROM cameras WHERE code = 'CAM-INS'")
            _mutate(
                engine,
                listen,
                "UPDATE cameras SET name = 'Kamera Ganti' WHERE id = %(camera_id)s",
                master.params,
            )
            _mutate(
                engine,
                listen,
                "UPDATE cameras SET is_online = true WHERE id = %(camera_id)s",
                master.params,
            )
            _mutate(
                engine,
                listen,
                "UPDATE cameras SET zone_id = %(zone_id)s "
                "WHERE id = %(camera_id)s",
                {"zone_id": other_zone, "camera_id": master.camera_id},
            )
            _mutate(
                engine,
                listen,
                "UPDATE cameras SET is_active = false WHERE id = %(camera_id)s",
                master.params,
            )
            _mutate(
                engine,
                listen,
                "UPDATE zones SET name = 'Zona C6 Ganti' WHERE id = %(zone_id)s",
                master.params,
            )
            _mutate(
                engine,
                listen,
                "UPDATE zones SET is_active = false WHERE id = %(zone_id)s",
                master.params,
            )
            _mutate(engine, listen, "DELETE FROM zones WHERE id = %s", (master.zone_id,))


def test_zone_invalidation_notifies_only_on_commit(engine):
    with master_rows(engine) as master, listener(engine) as listen:
        empty_zone = master.add_zone()
        with committed(engine) as connection:
            connection.exec_driver_sql(
                "UPDATE zones SET is_active = false WHERE id = %s", (master.zone_id,)
            )
            connection.exec_driver_sql("DELETE FROM zones WHERE id = %s", (empty_zone,))
            connection.rollback()
            connection.exec_driver_sql(
                "SELECT pg_notify(%s, 'after-rollback')", (CHANNEL,)
            )
            connection.commit()
        # A later committed signal is a barrier: no invalidation can precede it.
        assert _is_signal(listen.wait(), "after-rollback")


def test_zone_invalidation_downgrade_restores_rename_only(engine):
    with second_database(engine) as url:
        alembic_process(url, "upgrade", "head")
        alembic_process(url, "downgrade", "mapseed0001")
        other = disposable_engine(url)
        try:
            with master_rows(other) as master, listener(other) as listen:
                empty_zone = master.add_zone()
                with committed(other) as connection:
                    connection.exec_driver_sql(
                        "UPDATE zones SET is_active = false WHERE id = %s",
                        (master.zone_id,),
                    )
                    connection.exec_driver_sql(
                        "DELETE FROM zones WHERE id = %s", (empty_zone,)
                    )
                    connection.exec_driver_sql(
                        "SELECT pg_notify(%s, 'after-zone-writes')", (CHANNEL,)
                    )
                    connection.commit()
                assert _is_signal(listen.wait(), "after-zone-writes")
                _mutate(
                    other,
                    listen,
                    "UPDATE zones SET name = 'Downgraded zone' WHERE id = %(zone_id)s",
                    master.params,
                )
        finally:
            other.dispose()


def test_writer_cannot_read_or_mutate_other_data(engine):
    with master_rows(engine) as master, writer_role(engine) as role_url:
        writer = create_engine(role_url, poolclass=NullPool)
        try:
            with writer.connect() as connection:
                result = connection.exec_driver_sql(
                    WRITER_INSERT, master.params
                )
                assert result.rowcount == 1
                connection.commit()

            denials = [
                ("SELECT count(*) FROM detections", None),
                ("SELECT count(*) FROM users", None),
                (
                    "UPDATE cameras SET name = 'nope' WHERE id = %(camera_id)s",
                    master.params,
                ),
                ("DELETE FROM detections", None),
                (WRITER_INSERT_WITH_ID, master.params),
            ]
            for sql, params in denials:
                with (
                    writer.connect() as connection,
                    pytest.raises(DBAPIError, match="permission denied"),
                ):
                    if params is None:
                        connection.exec_driver_sql(sql)
                    else:
                        connection.exec_driver_sql(sql, params)
        finally:
            writer.dispose()


def test_c6_downgrade_keeps_data_and_disables_signal(engine):
    with second_database(engine) as url:
        alembic_process(url, "upgrade", "0007")
        other = disposable_engine(url)
        try:
            with master_rows(other) as master:
                with committed(other) as connection:
                    connection.exec_driver_sql(WRITER_INSERT, master.params)
                    connection.commit()

                def counts() -> dict[str, int]:
                    with committed(other) as connection:
                        return {
                            table: connection.exec_driver_sql(
                                f"SELECT count(*) FROM {table}"
                            ).scalar_one()
                            for table in ("floors", "zones", "cameras", "detections")
                        }

                before = counts()
                alembic_process(url, "upgrade", "c6evt0001")
                assert counts() == before

                with listener(other) as listen:
                    with committed(other) as connection:
                        connection.exec_driver_sql(WRITER_INSERT, master.params)
                        connection.commit()
                    assert _is_signal(listen.wait(2), str(master.zone_id))

                    alembic_process(url, "downgrade", "0007")
                    with committed(other) as connection:
                        assert (
                            connection.exec_driver_sql(
                                "SELECT count(*) FROM pg_trigger "
                                "WHERE tgname LIKE 'c6_%%'"
                            ).scalar_one()
                            == 0
                        )
                    listen.drain()
                    with committed(other) as connection:
                        connection.exec_driver_sql(WRITER_INSERT, master.params)
                        connection.commit()
                    assert listen.wait(0.5) is None

                    alembic_process(url, "upgrade", "c6evt0001")
                    with committed(other) as connection:
                        connection.exec_driver_sql(WRITER_INSERT, master.params)
                        connection.commit()
                    assert _is_signal(listen.wait(2), str(master.zone_id))

                after = counts()
                assert after["floors"] == before["floors"]
                assert after["zones"] == before["zones"]
                assert after["cameras"] == before["cameras"]
                assert after["detections"] == before["detections"] + 3
        finally:
            other.dispose()