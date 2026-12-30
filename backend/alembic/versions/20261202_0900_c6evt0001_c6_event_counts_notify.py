"""Signal C6 event-count invalidation on committed writes.

Revision ID: c6evt0001
Revises: 0007
Create Date: 2026-12-02 09:00:00
"""

from alembic import op

revision = "c6evt0001"
down_revision = "0007"
branch_labels = None
depends_on = None

_CHANNEL = "c6_event_counts_changed"
_FUNCTION = "c6_notify_event_counts"
_DETECTION_FUNCTION = "c6_notify_detection_zones"

_GENERIC_TRIGGERS = (
    ("cameras", "c6_cameras_insert_notify", "INSERT", ""),
    ("cameras", "c6_cameras_delete_notify", "DELETE", ""),
    (
        "cameras",
        "c6_cameras_update_notify",
        "UPDATE",
        " OF name, zone_id, is_active, is_online",
    ),
    ("zones", "c6_zones_update_notify", "UPDATE", " OF name"),
)


def upgrade():
    # Local to this migration transaction: a lock wait past 5s aborts the whole
    # upgrade instead of leaving a partially installed trigger set behind.
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(
        f"""
        CREATE FUNCTION {_FUNCTION}() RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            PERFORM pg_catalog.pg_notify('{_CHANNEL}', '');
            RETURN NULL;
        END;
        $$
        """
    )
    # Detection batches can span zones. The transition table gives the exact
    # zones; one NOTIFY with a CSV of distinct zone_ids lets the listener skip
    # unrelated filters. An empty payload means broadcast (too long / generic).
    op.execute(
        f"""
        CREATE FUNCTION {_DETECTION_FUNCTION}() RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            changed_zones text;
        BEGIN
            SELECT string_agg(DISTINCT zone_id::text, ',' ORDER BY zone_id::text)
            INTO changed_zones
            FROM new_rows;
            IF changed_zones IS NOT NULL THEN
                IF char_length(changed_zones) > 7900 THEN
                    changed_zones := '';
                END IF;
                PERFORM pg_catalog.pg_notify('{_CHANNEL}', changed_zones);
            END IF;
            RETURN NULL;
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER c6_detections_insert_notify AFTER INSERT ON detections "
        "REFERENCING NEW TABLE AS new_rows FOR EACH STATEMENT "
        f"EXECUTE FUNCTION {_DETECTION_FUNCTION}()"
    )
    for table, name, event, columns in _GENERIC_TRIGGERS:
        op.execute(
            f"CREATE TRIGGER {name} AFTER {event}{columns} ON {table} "
            f"FOR EACH STATEMENT EXECUTE FUNCTION {_FUNCTION}()"
        )


def downgrade():
    # Drop triggers before the functions they execute; data is never touched.
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("DROP TRIGGER IF EXISTS c6_detections_insert_notify ON detections")
    for table, name, _event, _columns in _GENERIC_TRIGGERS:
        op.execute(f"DROP TRIGGER IF EXISTS {name} ON {table}")
    op.execute(f"DROP FUNCTION IF EXISTS {_DETECTION_FUNCTION}()")
    op.execute(f"DROP FUNCTION IF EXISTS {_FUNCTION}()")