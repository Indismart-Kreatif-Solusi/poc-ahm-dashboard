"""Signal inserted detection ids to the live events stream."""

from alembic import op

revision = "live0001"
down_revision = "c6zone0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    # NOTIFY payloads are capped below 8000 bytes; '*' means the batch was too
    # large to list, so the listener closes its streams and clients refetch.
    op.execute(
        """
        CREATE FUNCTION live_notify_detections() RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            inserted_ids text;
        BEGIN
            SELECT string_agg(id::text, ',' ORDER BY id)
            INTO inserted_ids
            FROM new_rows;
            IF inserted_ids IS NOT NULL THEN
                IF char_length(inserted_ids) > 7900 THEN
                    inserted_ids := '*';
                END IF;
                PERFORM pg_catalog.pg_notify('live_events_changed', inserted_ids);
            END IF;
            RETURN NULL;
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER live_detections_insert_notify AFTER INSERT ON detections "
        "REFERENCING NEW TABLE AS new_rows FOR EACH STATEMENT "
        "EXECUTE FUNCTION live_notify_detections()"
    )


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("DROP TRIGGER live_detections_insert_notify ON detections")
    op.execute("DROP FUNCTION live_notify_detections()")
