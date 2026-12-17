"""Calibrate only recognized Basement P1 seed geometry, without overwriting edits."""

import json
import logging

from sqlalchemy import text

from alembic import op

revision = "mapseed0001"
down_revision = "authname0001"
branch_labels = None
depends_on = None

# Frozen historical data. Never import mutable application seed constants here.
_ZONES = (
    ("Area Tengah", (0.254, 0.415, 0.793, 0.588), (330, 380, 890, 680)),
    ("Ramp Masuk", (0.13, 0.219, 0.25, 0.289), (120, 290, 310, 470)),
    ("Blok Utara", (0.292, 0.138, 0.743, 0.242), (300, 110, 900, 330)),
    ("Blok Selatan", (0.18, 0.688, 0.874, 0.826), (200, 700, 960, 910)),
    ("Gerbang Keluar", (0.817, 0.819, 0.982, 0.879), (330, 925, 890, 1055)),
)
_CAMERAS = (
    ("CAM-01", "Ramp Masuk", "CAM-01 Ramp Masuk", 0.13, 0.255, 0.1570, 0.4455),
    ("CAM-02", "Area Tengah", "CAM-02 Area Tengah A", 0.42, 0.575, 0.3318, 0.5908),
    ("CAM-03", "Area Tengah", "CAM-03 Area Tengah B", 0.68, 0.575, 0.6815, 0.5908),
    ("CAM-04", "Blok Utara", "CAM-04 Blok Utara", 0.47, 0.19, 0.4983, 0.2820),
    ("CAM-05", "Blok Selatan", "CAM-05 Blok Selatan", 0.47, 0.757, 0.4996, 0.7906),
    ("CAM-06", "Gerbang Keluar", "CAM-06 Gerbang Keluar", 0.9, 0.849, 0.4983, 0.9269),
)


def _points(l, t, r, b, width=1, height=1):
    return [[x / width, y / height] for x, y in ((l, t), (r, t), (r, b), (l, b))]


def upgrade():
    # RETURNING gates both child updates on the floor's original image, even in --sql scripts.
    statement = text("""
        WITH updated_floor AS (
            UPDATE floors SET image_url='https://i.ibb.co.com/4nkKCDbK/floorplan-parking-lot.png'
            WHERE lower(name)=lower('Basement P1') AND image_width=1201 AND image_height=1101
              AND image_url='https://cdn.ahm.local/maps/basement-p1.png'
            RETURNING id
        ), matched_zones AS (
            SELECT z.id, seed.name, seed.old_shape, seed.new_shape
            FROM updated_floor f JOIN zones z ON z.floor_id=f.id
            JOIN jsonb_to_recordset(CAST(:zones AS jsonb))
                AS seed(name text, old_shape jsonb, new_shape jsonb)
                ON lower(z.name)=lower(seed.name)
            FOR UPDATE OF z
        ), updated_zones AS (
            UPDATE zones z SET shape=m.new_shape FROM matched_zones m
            WHERE z.id=m.id AND z.shape=m.old_shape
            RETURNING z.id
        ), updated_cameras AS (
            UPDATE cameras c SET position_x=seed.nx, position_y=seed.ny
            FROM matched_zones m
            JOIN jsonb_to_recordset(CAST(:cameras AS jsonb))
                AS seed(code text, zone text, name text, x numeric, y numeric, nx numeric, ny numeric)
                ON m.name=seed.zone
            WHERE c.zone_id=m.id AND lower(c.code)=lower(seed.code) AND lower(c.name)=lower(seed.name)
              AND c.position_x=seed.x AND c.position_y=seed.y
            RETURNING c.id
        )
        SELECT (SELECT count(*) FROM updated_floor) AS floors,
               (SELECT count(*) FROM updated_zones) AS zones,
               (SELECT count(*) FROM updated_cameras) AS cameras
    """).bindparams(
        zones=json.dumps([
            {"name": name, "old_shape": _points(*old), "new_shape": _points(*new, 1201, 1101)}
            for name, old, new in _ZONES
        ]),
        cameras=json.dumps([
            dict(zip(("code", "zone", "name", "x", "y", "nx", "ny"), camera, strict=True))
            for camera in _CAMERAS
        ]),
    )
    if op.get_context().as_sql:
        op.execute(statement)
        return

    floors, zones, cameras = op.get_bind().execute(statement).one()
    logging.getLogger("alembic.runtime.migration").info(
        "M1 seed updated/skipped: floors=%d/%d zones=%d/%d cameras=%d/%d",
        floors, 1 - floors, zones, len(_ZONES) - zones, cameras, len(_CAMERAS) - cameras,
    )


def downgrade():
    # No schema changes. Reverting coordinates would discard later operator edits.
    logging.getLogger("alembic.runtime.migration").info("M1 data retained on downgrade")
