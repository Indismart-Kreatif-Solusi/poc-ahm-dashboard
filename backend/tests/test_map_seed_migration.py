from decimal import Decimal
from io import StringIO

import pytest
from alembic.config import Config
from c6_helpers import BACKEND_DIR, alembic_process, disposable_engine, second_database
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlmodel import col

from alembic import command
from app import seed
from app.models import Camera, Floor, Zone

OLD_BOXES = [(0.254, 0.415, 0.793, 0.588), (0.13, 0.219, 0.25, 0.289),
             (0.292, 0.138, 0.743, 0.242), (0.18, 0.688, 0.874, 0.826),
             (0.817, 0.819, 0.982, 0.879)]
OLD_MARKERS = [(0.13, 0.255), (0.42, 0.575), (0.68, 0.575),
               (0.47, 0.19), (0.47, 0.757), (0.9, 0.849)]
OLD_URL = 'https://cdn.ahm.local/maps/basement-p1.png'


@pytest.mark.parametrize('scenario,offline', [
    ('legacy', False), ('custom_objects', False), ('custom_image', False), ('current', False),
    pytest.param('custom_objects', True, id='offline-custom-objects'),
])
def test_migration_only_changes_recognized_seed_values(engine, scenario, offline):
    with second_database(engine) as url:
        alembic_process(url, 'upgrade', 'authname0001')
        db = disposable_engine(url)
        try:
            with Session(db) as s:
                other = Floor(name='Other', image_url='https://example.org/other.png')
                s.add(other)
                s.flush()
                seed.seed(s)
                floor = s.scalars(select(Floor).where(col(Floor.name) == 'Basement P1')).one()
                zones = s.scalars(select(Zone).order_by(col(Zone.sort_order))).all()
                cams = s.scalars(select(Camera).order_by(col(Camera.code))).all()
                if scenario != 'current':
                    floor.image_url = OLD_URL
                    for z, (l, t, r, b) in zip(zones, OLD_BOXES, strict=True):
                        z.shape = [[l, t], [r, t], [r, b], [l, b]]
                    for cam, (x, y) in zip(cams, OLD_MARKERS, strict=True):
                        cam.position_x, cam.position_y = Decimal(str(x)), Decimal(str(y))
                if scenario == 'custom_image':
                    floor.image_width = 1200
                if scenario == 'custom_objects':
                    zones[0].shape = [[0, 0], [1, 0], [0, 1]]
                    cams[0].position_x = seed.CAMERAS[0]['position_x']
                    moved_zone_id = zones[2].id
                    assert moved_zone_id is not None and other.id is not None
                    cams[1].zone_id = moved_zone_id
                    cams[2].name = 'Renamed camera'
                    zones[3].name = 'Renamed zone'
                    zones[4].floor_id = other.id
                zones[0].capacity = 723
                cams[0].stream_url = 'https://example.org/custom-stream'
                cams[0].is_active = False
                s.commit()
                expected_zones = {z.id: (z.name, z.floor_id, z.capacity, seed.ZONES[i]['shape']
                                  if scenario == 'legacy' or (scenario == 'custom_objects' and i in (1, 2)) else z.shape)
                                  for i, z in enumerate(zones)}
                expected_cams = {c.id: (c.name, c.zone_id, c.stream_url, c.is_active,
                                 (seed.CAMERAS[i]['position_x'], seed.CAMERAS[i]['position_y'])
                                 if scenario == 'legacy' or (scenario == 'custom_objects' and i == 3)
                                 else (c.position_x, c.position_y)) for i, c in enumerate(cams)}
            if offline:
                sql = StringIO()
                config = Config(output_buffer=sql)
                config.set_main_option('script_location', str(BACKEND_DIR / 'alembic'))
                command.upgrade(config, 'authname0001:mapseed0001', sql=True)
                with db.connect().execution_options(isolation_level='AUTOCOMMIT') as conn:
                    conn.exec_driver_sql(sql.getvalue())
            else:
                alembic_process(url, 'upgrade', 'mapseed0001')
            with Session(db) as s:
                floors = {f.name: (f.image_url, f.image_width) for f in s.scalars(select(Floor))}
                assert floors['Other'] == ('https://example.org/other.png', None)
                assert floors['Basement P1'] == ((OLD_URL, 1200) if scenario == 'custom_image'
                                                else (seed.FLOOR['image_url'], 1201))
                assert {z.id: (z.name, z.floor_id, z.capacity, z.shape) for z in s.scalars(select(Zone))} == expected_zones
                assert {c.id: (c.name, c.zone_id, c.stream_url, c.is_active, (c.position_x, c.position_y))
                        for c in s.scalars(select(Camera))} == expected_cams
        finally:
            db.dispose()
