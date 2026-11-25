from sqlalchemy.exc import OperationalError


def test_health_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_returns_503_when_database_is_down(client, monkeypatch):
    def boom() -> None:
        raise OperationalError("SELECT 1", {}, Exception("down"))

    monkeypatch.setattr("app.main._db_ping", boom)

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "error",
        "success": False,
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "Database tidak dapat dihubungi",
        },
    }
