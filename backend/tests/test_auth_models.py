from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import User


def _user(**overrides) -> User:
    values: dict[str, Any] = {
        "username": "admin",
        "password_hash": "x",
        "full_name": "Administrator",
        "role": "admin",
        "position": "Safety Officer",
        "shift": "Shift 2",
    }
    values.update(overrides)
    return User(**values)


def test_username_unique_case_insensitive(session):
    session.add(_user(username="Admin"))
    session.commit()

    session.add(_user(username="admin"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_role_check_constraint(session):
    session.add(_user(role="superadmin"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
