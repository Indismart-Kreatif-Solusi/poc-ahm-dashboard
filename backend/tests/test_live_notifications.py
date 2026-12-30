from c6_helpers import committed, disposable_engine, listener, master_rows, writer_role

LIVE = "live_events_changed"
INSERT_TWO = (
    "INSERT INTO detections (kind, detected_at, zone_id, camera_id, direction) VALUES "
    "('people_flow', now(), %(zone_id)s, %(camera_id)s, 'IN'), "
    "('people_flow', now(), %(zone_id)s, %(camera_id)s, 'OUT')"
)


def _execute(engine, sql, params=None):
    with committed(engine) as connection:
        connection.exec_driver_sql(sql, params)
        connection.commit()


def test_writer_insert_signals_row_ids_after_commit(engine):
    with master_rows(engine) as master, writer_role(engine) as url:
        writer_engine = disposable_engine(url)
        try:
            with listener(engine, LIVE) as live, committed(writer_engine) as writer:
                writer.exec_driver_sql(INSERT_TWO, master.params)
                assert live.wait(0.5) is None
                writer.commit()
                note = live.wait(2)
        finally:
            writer_engine.dispose()
        with committed(engine) as connection:
            ids = connection.exec_driver_sql(
                "SELECT id FROM detections WHERE zone_id = %(zone_id)s ORDER BY id", master.params
            ).scalars().all()
    assert note is not None and note.channel == LIVE
    assert [int(part) for part in note.payload.split(",")] == ids


def test_oversized_batch_signals_surge_marker(engine):
    with master_rows(engine) as master, listener(engine, LIVE) as live:
        _execute(
            engine,
            "INSERT INTO detections (kind, detected_at, zone_id, camera_id, direction) "
            "SELECT 'people_flow', now(), %(zone_id)s, %(camera_id)s, 'IN' FROM generate_series(1, 4000)",
            master.params,
        )
        note = live.wait(5)
        assert note is not None and note.payload == "*"


def test_live_trigger_is_statement_level(engine):
    with committed(engine) as connection:
        rows = connection.exec_driver_sql(
            "SELECT tgname, tgtype FROM pg_trigger WHERE NOT tgisinternal AND tgname LIKE 'live_%%'"
        ).all()
    assert dict(rows) == {"live_detections_insert_notify": 4}
