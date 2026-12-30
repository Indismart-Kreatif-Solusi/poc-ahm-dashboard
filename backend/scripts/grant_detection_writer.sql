-- C6 detection writer grants. Run as a DBA after the ahm_detection_writer
-- group role exists, once per database.
--
-- The worker appends detections only: explicit column INSERT without
-- RETURNING, id, or created_at. It gets no SELECT, no DDL, no ownership,
-- and no application-role membership.

GRANT USAGE ON SCHEMA public TO ahm_detection_writer;

GRANT INSERT (
    kind, detected_at, zone_id, camera_id, direction, violation_type,
    snapshot_key, thumbnail_key, bounding_boxes, confidence, description
) ON TABLE public.detections TO ahm_detection_writer;

DO $$
DECLARE
    id_sequence text := pg_get_serial_sequence('public.detections', 'id');
BEGIN
    IF id_sequence IS NULL THEN
        RAISE EXCEPTION 'detections.id has no sequence; C6 writer grant aborted';
    END IF;
    EXECUTE 'GRANT USAGE ON SEQUENCE ' || id_sequence
        || ' TO ahm_detection_writer';
END
$$;