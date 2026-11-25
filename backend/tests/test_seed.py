"""Tests for `app.seed.seed` idempotency and case-insensitive matching."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app import seed
from app.models import Camera, Floor, Zone


def _count(session: Session, model) -> int:
    return session.execute(select(func.count()).select_from(model)).scalar_one()


def test_seed_first_run_creates_floor_zones_cameras(session: Session) -> None:
    assert seed.seed(session) == (1, 5, 6)

    assert _count(session, Floor) == 1
    assert _count(session, Zone) == 5
    assert _count(session, Camera) == 6

    cam05 = session.execute(
        select(Camera).where(col(Camera.code) == "CAM-05")
    ).scalar_one()
    assert cam05.is_online is False

    names = session.execute(select(col(Zone.name)).order_by(col(Zone.sort_order))).scalars().all()
    assert names == [z["name"] for z in seed.ZONES]


def test_seed_is_idempotent(session: Session) -> None:
    assert seed.seed(session) == (1, 5, 6)
    assert seed.seed(session) == (0, 0, 0)

    assert _count(session, Floor) == 1
    assert _count(session, Zone) == 5
    assert _count(session, Camera) == 6


def test_seed_skips_existing_zone_case_insensitively(
    session: Session, zone_factory
) -> None:
    zone = zone_factory(name="area tengah", capacity=1)

    assert seed.seed(session) == (1, 4, 6)

    session.refresh(zone)
    assert zone.capacity == 1

    matching = session.execute(
        select(func.count())
        .select_from(Zone)
        .where(func.lower(col(Zone.name)) == "area tengah")
    ).scalar_one()
    assert matching == 1


def test_seed_reuses_existing_floor_case_insensitively(session: Session) -> None:
    session.add(Floor(name="basement p1"))
    session.commit()

    assert seed.seed(session) == (0, 5, 6)
    assert _count(session, Floor) == 1


def test_seed_skips_existing_camera_by_code(
    session: Session, zone_factory, camera_factory
) -> None:
    zone = zone_factory(name="Ramp Masuk")
    camera = camera_factory(zone, code="cam-01", is_online=False)

    assert seed.seed(session) == (1, 4, 5)

    session.refresh(camera)
    assert camera.is_online is False


def test_seed_raises_when_camera_zone_missing(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad_camera = dict(seed.CAMERAS[0])
    bad_camera["zone"] = "Tidak Ada"
    monkeypatch.setattr(seed, "CAMERAS", [bad_camera])

    with pytest.raises(RuntimeError, match="Tidak Ada"):
        seed.seed(session)

    session.rollback()
