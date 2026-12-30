"""Tests for `app.seed.seed` idempotency and case-insensitive matching."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlmodel import col

from app import seed
from app.models import Camera, Floor, Zone


def _count(session: Session, model) -> int:
    return session.execute(select(func.count()).select_from(model)).scalar_one()


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("ADMIN_USERNAME", "  ", "ADMIN_USERNAME"),
        ("ADMIN_PASSWORD", "", "ADMIN_PASSWORD"),
        ("VIEWER_USERNAME", "", "VIEWER_USERNAME"),
        ("VIEWER_PASSWORD", "  ", "VIEWER_PASSWORD"),
        ("ADMIN_USERNAME", "x" * 51, "ADMIN_USERNAME"),
        ("VIEWER_USERNAME", "x" * 51, "VIEWER_USERNAME"),
        ("ADMIN_PASSWORD", "x" * 201, "ADMIN_PASSWORD"),
        ("ADMIN_USERNAME", "broken\0name", "ADMIN_USERNAME"),
        ("VIEWER_USERNAME", "broken\0name", "VIEWER_USERNAME"),
        ("VIEWER_PASSWORD", "x" * 201, "VIEWER_PASSWORD"),
        ("VIEWER_USERNAME", " ADMIN ", "harus berbeda"),
        ("ADMIN_PASSWORD", "not-usable\0", "ADMIN_PASSWORD"),
        ("VIEWER_PASSWORD", "not-usable\0", "VIEWER_PASSWORD"),
    ],
)
def test_seed_rejects_invalid_bootstrap_credentials_before_queries(monkeypatch, field, value, message):
    def no_database(*args, **kwargs):
        pytest.fail("Invalid seed credentials must be rejected before touching the database")

    monkeypatch.setattr(seed.settings, field, value)
    monkeypatch.setattr(Session, "execute", no_database)
    with Session() as session, pytest.raises(ValueError, match=message):
        seed.seed(session)


def test_seed_cli_requires_bootstrap_credentials_but_not_jwt(session, monkeypatch):
    from app.core.security import verify_password
    from app.models import User

    monkeypatch.setattr(seed.settings, "JWT_SECRET", "")
    monkeypatch.setattr(seed.settings, "ADMIN_USERNAME", " first-admin ")
    monkeypatch.setattr(seed.settings, "ADMIN_PASSWORD", "middle\0allowed")
    monkeypatch.setattr(seed.settings, "VIEWER_USERNAME", "first-viewer")
    monkeypatch.setattr(seed, "engine", session.connection())

    seed.main()

    admin = session.execute(select(User).where(col(User.username) == "first-admin")).scalar_one()
    viewer = session.execute(select(User).where(col(User.username) == "first-viewer")).scalar_one()
    assert admin.role == "admin"
    assert verify_password("middle\0allowed", admin.password_hash)
    assert viewer.role == "viewer"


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

    denah = session.scalars(select(Floor)).one()
    assert (denah.image_url, denah.image_width, denah.image_height) == (
        "https://i.ibb.co.com/4nkKCDbK/floorplan-parking-lot.png", 1201, 1101
    )
    boxes = [(330, 380, 890, 680), (120, 290, 310, 470), (300, 110, 900, 330),
             (200, 700, 960, 910), (330, 925, 890, 1055)]
    for zone, (l, t, r, b) in zip(
        session.scalars(select(Zone).order_by(col(Zone.sort_order))), boxes, strict=True
    ):
        assert zone.shape is not None
        for (x, y), expected in zip(zone.shape, [(l, t), (r, t), (r, b), (l, b)], strict=True):
            assert (x * 1201, y * 1101) == pytest.approx(expected, abs=0.099)
    centers = [(188.5, 490.5), (398.5, 650.5), (818.5, 650.5),
               (598.5, 310.5), (600, 870.5), (598.5, 1020.5)]
    for camera, center in zip(
        session.scalars(select(Camera).order_by(col(Camera.code))), centers, strict=True
    ):
        assert camera.position_x is not None and camera.position_y is not None
        assert (float(camera.position_x) * 1201, float(camera.position_y) * 1101) == pytest.approx(center, abs=0.099)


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


def test_seed_creates_admin(session):
    from app.config import settings
    from app.core.security import verify_password
    from app.core.time import iso_wib
    from app.models import User

    seed.seed(session)

    user = session.execute(
        select(User).where(func.lower(col(User.username)) == settings.ADMIN_USERNAME.lower())
    ).scalars().one()
    assert user.role == "admin"
    assert user.is_active is True
    assert verify_password(settings.ADMIN_PASSWORD, user.password_hash)
    assert iso_wib(user.last_login_at) == "2026-11-16T07:58:00+07:00"


def test_seed_preserves_existing_admin_credentials_and_state(session):
    from app.config import settings
    from app.core.security import hash_password, verify_password
    from app.models import User

    session.add(
        User(
            username=settings.ADMIN_USERNAME,
            password_hash=hash_password("lama"),
            full_name="Admin Lama",
            role="viewer",
            position="Safety Officer",
            shift="Shift 2",
            is_active=False,
        )
    )
    session.commit()

    seed.seed(session)

    user = session.execute(
        select(User).where(
            func.lower(col(User.username)) == settings.ADMIN_USERNAME.lower()
        )
    ).scalars().one()
    assert verify_password("lama", user.password_hash)
    assert not verify_password(settings.ADMIN_PASSWORD, user.password_hash)
    assert user.role == "viewer"
    assert user.is_active is False
    assert user.full_name == "Admin Lama"


def test_seed_creates_viewer(session):
    from app.config import settings
    from app.core.security import verify_password
    from app.models import User

    seed.seed(session)

    user = session.execute(
        select(User).where(
            func.lower(col(User.username)) == settings.VIEWER_USERNAME.lower()
        )
    ).scalars().one()
    assert user.role == "viewer"
    assert user.is_active is True
    assert user.last_login_at is None
    assert verify_password(settings.VIEWER_PASSWORD, user.password_hash)


def test_seed_does_not_duplicate_viewer(session):
    from app.config import settings
    from app.models import User

    seed.seed(session)
    seed.seed(session)

    count = session.execute(
        select(func.count())
        .select_from(User)
        .where(func.lower(col(User.username)) == settings.VIEWER_USERNAME.lower())
    ).scalar_one()
    assert count == 1


def test_seed_preserves_password_and_active_session_when_config_changes(
    session, client, monkeypatch
):
    from app.config import settings
    from app.core.security import verify_password
    from app.models import User

    seed.seed(session)
    admin = session.execute(
        select(User).where(
            func.lower(col(User.username)) == settings.ADMIN_USERNAME.lower()
        )
    ).scalars().one()
    old_password = settings.ADMIN_PASSWORD
    login = client.post(
        "/api/v1/auth/login",
        json={"username": settings.ADMIN_USERNAME, "password": old_password},
    )
    assert login.status_code == 200
    tokens = login.json()["data"]

    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "password-baru")
    seed.seed(session)

    session.refresh(admin)
    assert not verify_password("password-baru", admin.password_hash)
    assert verify_password(old_password, admin.password_hash)
    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    refreshed = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 200


@pytest.mark.parametrize("engine", ["tr_icu"], indirect=True)
def test_seed_reuses_ascii_account_in_turkish_locale(session, client, user_factory, monkeypatch):
    from app.config import settings
    from app.core.security import hash_password
    from app.models import AuthSession, User

    user = user_factory(username="Admin", role="viewer")
    user.password_hash = hash_password("original-password")
    session.commit()
    session.refresh(user)  # The generation was advanced by the database trigger.
    login = client.post(
        "/api/v1/auth/login", json={"username": "Admin", "password": "original-password"}
    )
    assert login.status_code == 200
    tokens = login.json()["data"]
    user.username = "ADMIN"
    session.commit()
    session.refresh(user)
    old_session = session.scalars(select(AuthSession)).one()
    original = (user.id, user.password_hash, user.auth_generation)
    assert old_session.auth_generation == user.auth_generation == 1

    monkeypatch.setattr(settings, "ADMIN_USERNAME", "\t Admin \u00a0")
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "replacement-password")
    seed.seed(session)

    assert _count(session, User) == 2  # Existing admin match plus the new viewer.
    session.refresh(user)
    session.refresh(old_session)
    assert (user.id, user.password_hash, user.auth_generation) == original
    assert (user.username, user.role, user.is_active) == ("ADMIN", "viewer", True)
    assert old_session.revoked_at is None
    me = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["data"]["id"] == user.id
    assert client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    ).status_code == 200


def test_seed_preserves_disabled_account_without_reviving_session(session, client):
    from app.config import settings
    from app.models import User

    seed.seed(session)
    credentials = {
        "username": settings.ADMIN_USERNAME,
        "password": settings.ADMIN_PASSWORD,
    }
    login = client.post("/api/v1/auth/login", json=credentials)
    assert login.status_code == 200
    tokens = login.json()["data"]
    user_id = tokens["user"]["id"]
    admin = session.get(User, user_id)
    assert admin is not None
    admin.is_active = False
    session.commit()

    seed.seed(session)

    session.refresh(admin)
    assert admin.is_active is False
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

    # Direct reactivation is test setup, not an account-management feature.
    admin.is_active = True
    session.commit()
    stale_access = client.get("/api/v1/auth/me", headers=headers)
    assert stale_access.status_code == 401
    assert stale_access.json()["error"]["code"] == "UNAUTHORIZED"
    stale_refresh = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert stale_refresh.status_code == 401
    assert stale_refresh.json()["error"]["code"] == "UNAUTHORIZED"

    fresh_login = client.post("/api/v1/auth/login", json=credentials)
    assert fresh_login.status_code == 200
    fresh_tokens = fresh_login.json()["data"]
    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {fresh_tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["data"]["id"] == user_id


def test_seed_keeps_refresh_tokens_when_password_unchanged(session):
    import uuid
    from datetime import timedelta

    from app.config import settings
    from app.core.time import now_utc
    from app.models import RefreshToken, User

    seed.seed(session)
    admin = session.execute(
        select(User).where(
            func.lower(col(User.username)) == settings.ADMIN_USERNAME.lower()
        )
    ).scalars().one()
    token = RefreshToken(
        user_id=admin.id,
        jti=uuid.uuid4(),
        expires_at=now_utc() + timedelta(days=1),
    )
    session.add(token)
    session.commit()

    seed.seed(session)

    session.expire_all()
    row = session.execute(select(RefreshToken)).scalars().one()
    assert row.revoked_at is None


def test_seed_validates_zone_even_when_camera_name_exists(
    session, zone_factory, camera_factory, monkeypatch
) -> None:
    bad_camera = dict(seed.CAMERAS[0])
    bad_camera["zone"] = "Tidak Ada"
    monkeypatch.setattr(seed, "CAMERAS", [bad_camera])

    zone = zone_factory(name="Ramp Masuk")
    camera_factory(zone, code="CAM-99", name=bad_camera["name"])

    with pytest.raises(RuntimeError, match="Tidak Ada"):
        seed.seed(session)

    session.rollback()


def test_seed_skips_existing_camera_by_name_with_different_code(
    session: Session, zone_factory, camera_factory
) -> None:
    zone = zone_factory(name="Ramp Masuk")
    camera_factory(zone, code="CAM-99", name="CAM-01 Ramp Masuk")

    assert seed.seed(session) == (1, 4, 5)

    codes = session.execute(
        select(col(Camera.code)).order_by(col(Camera.code))
    ).scalars().all()
    assert "CAM-99" in codes
    assert "CAM-01" not in codes


def test_seed_rejects_invalid_polygon(session, monkeypatch) -> None:
    bad_zone = dict(seed.ZONES[0])
    bad_zone["shape"] = [[0.1, 0.1], [0.2, 0.2]]
    monkeypatch.setattr(seed, "ZONES", [bad_zone])

    with pytest.raises(ValueError, match="minimal 3 titik"):
        seed.seed(session)

    session.rollback()


@pytest.mark.parametrize("engine", [True], indirect=True, ids=["c_utf8"])
def test_seed_links_each_camera_to_its_database_distinct_zone(
    session: Session, zone_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    ascii_zone = zone_factory(name="Blok Utara", capacity=3)
    kelvin_zone = zone_factory(name="BloK Utara", capacity=7, is_active=False)
    template = seed.ZONES[2]
    monkeypatch.setattr(seed, "ZONES", [template, {**template, "name": "BloK Utara"}])
    camera = seed.CAMERAS[0]
    monkeypatch.setattr(seed, "CAMERAS", [
        {**camera, "code": "CAM-A", "name": "North A", "zone": "BLOK UTARA"},
        {**camera, "code": "CAM-B", "name": "North B", "zone": "BLOK UTARA"},
    ])

    def links():
        return {
            code: zone_id
            for code, zone_id in session.execute(select(col(Camera.code), col(Camera.zone_id)))
        }

    assert seed.seed(session) == (1, 0, 2)
    expected = {"CAM-A": ascii_zone.id, "CAM-B": kelvin_zone.id}
    assert links() == expected
    assert seed.seed(session) == (0, 0, 0)
    assert links() == expected
    assert _count(session, Zone) == 2
    assert _count(session, Floor) == 2
    session.refresh(ascii_zone)
    session.refresh(kelvin_zone)
    assert (ascii_zone.name, ascii_zone.capacity, ascii_zone.is_active) == ("Blok Utara", 3, True)
    assert (kelvin_zone.name, kelvin_zone.capacity, kelvin_zone.is_active) == ("BloK Utara", 7, False)


@pytest.mark.parametrize("engine", [True], indirect=True, ids=["c_utf8"])
def test_seed_floor_creation_and_reuse_use_database_name_equality(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    ascii_floor = Floor(name="Blok Lantai", sort_order=8, is_active=False)
    session.add(ascii_floor)
    session.flush()
    monkeypatch.setattr(seed, "FLOOR", {**seed.FLOOR, "name": "BloK Lantai"})
    monkeypatch.setattr(seed, "ZONES", [seed.ZONES[0]])
    monkeypatch.setattr(seed, "CAMERAS", [])

    assert seed.seed(session) == (1, 1, 0)
    kelvin_floor = session.execute(select(Floor).where(col(Floor.name) == "BloK Lantai")).scalar_one()
    assert session.execute(select(col(Zone.floor_id))).scalar_one() == kelvin_floor.id

    monkeypatch.setattr(seed, "FLOOR", {**seed.FLOOR, "name": "BLOK LANTAI", "sort_order": 12})
    assert seed.seed(session) == (0, 0, 0)
    assert _count(session, Floor) == 2
    session.refresh(ascii_floor)
    session.refresh(kelvin_floor)
    assert (ascii_floor.name, ascii_floor.sort_order, ascii_floor.is_active) == ("Blok Lantai", 8, False)
    assert (kelvin_floor.name, kelvin_floor.sort_order) == ("BloK Lantai", 0)


@pytest.mark.parametrize("engine", [True], indirect=True, ids=["c_utf8"])
def test_seed_zone_creation_and_reuse_use_database_name_equality(
    session: Session, zone_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    zone_factory(name="Blok Utara")
    template = seed.ZONES[2]
    monkeypatch.setattr(seed, "ZONES", [{**template, "name": "BloK Utara", "capacity": 7}])
    monkeypatch.setattr(seed, "CAMERAS", [])
    assert seed.seed(session) == (1, 1, 0)

    monkeypatch.setattr(seed, "ZONES", [{**template, "name": "BLOK UTARA", "capacity": 9}])
    assert seed.seed(session) == (0, 0, 0)
    assert set(session.execute(select(col(Zone.name), col(Zone.capacity))).all()) == {
        ("Blok Utara", 10), ("BloK Utara", 7)
    }


@pytest.mark.parametrize("engine", [True], indirect=True, ids=["c_utf8"])
@pytest.mark.parametrize(
    ("existing_code", "existing_name", "code", "name", "zone_name", "added"),
    [
        pytest.param("cam-k", "Kamera", "CAM-K", "New camera", "Ramp Masuk", 1, id="distinct-code"),
        pytest.param("cam-K", "Kamera", "CAM-K", "New camera", "Tidak Ada", 0, id="same-code-skips-zone"),
        pytest.param("cam-k", "Kamera", "CAM-01", "  Kamera  ", "Ramp Masuk", 1, id="distinct-name"),
        pytest.param("cam-k", "KAMERA", "CAM-01", "  Kamera  ", "Ramp Masuk", 0, id="same-name-skips"),
    ],
)
def test_seed_camera_skips_use_database_equality(
    session: Session, zone_factory, camera_factory, monkeypatch: pytest.MonkeyPatch,
    existing_code: str, existing_name: str, code: str, name: str, zone_name: str, added: int
) -> None:
    destination = zone_factory(name="Ramp Masuk")
    existing_zone = zone_factory()
    camera_factory(existing_zone, code=existing_code, name=existing_name, is_active=False)
    monkeypatch.setattr(seed, "ZONES", [])
    monkeypatch.setattr(seed, "CAMERAS", [
        {**seed.CAMERAS[0], "code": code, "name": name, "zone": zone_name},
    ])

    assert seed.seed(session) == (1, 0, added)
    expected: set[tuple[str, str, int | None, bool]] = {
        (existing_code, existing_name, existing_zone.id, False),
    }
    if added:
        expected.add((code, name.strip(), destination.id, True))
    cameras = select(col(Camera.code), col(Camera.name), col(Camera.zone_id), col(Camera.is_active))
    assert set(session.execute(cameras).all()) == expected
    assert seed.seed(session) == (0, 0, 0)
    assert set(session.execute(cameras).all()) == expected
