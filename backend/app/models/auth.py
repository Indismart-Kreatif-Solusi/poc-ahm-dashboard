import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    column,
    text,
)
from sqlmodel import Field, SQLModel

from app.core.time import now_utc
from app.core.username import username_key_sql

from .base import created_at_column, updated_at_column


class User(SQLModel, table=True):
    __tablename__ = "users"  # type: ignore

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(max_length=50)
    password_hash: str = Field(max_length=255)
    full_name: str = Field(max_length=100)
    role: str = Field(default="viewer", max_length=20)
    position: str = Field(max_length=80)
    shift: str = Field(max_length=20)
    avatar_url: str | None = Field(default=None, max_length=500)
    is_active: bool = True
    auth_generation: int = Field(
        default=0, sa_column=Column(BigInteger, nullable=False, server_default=text("0"))
    )
    last_login_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    created_at: datetime = Field(default_factory=now_utc, sa_column=created_at_column())
    updated_at: datetime = Field(default_factory=now_utc, sa_column=updated_at_column())

    __table_args__ = (
        CheckConstraint("role IN ('admin', 'viewer')", name="ck_users_role"),
        Index("uq_users_username_ascii_key", username_key_sql(column("username", String())), unique=True),
    )


class AuthSession(SQLModel, table=True):
    __tablename__ = "auth_sessions"  # type: ignore

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: int = Field(foreign_key="users.id", ondelete="CASCADE")
    auth_generation: int = Field(
        default=0, sa_column=Column(BigInteger, nullable=False, server_default=text("0"))
    )
    expires_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
    revoked_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    created_at: datetime = Field(default_factory=now_utc, sa_column=created_at_column())


class RefreshToken(SQLModel, table=True):
    __tablename__ = "refresh_tokens"  # type: ignore

    id: int | None = Field(default=None, sa_column=Column(BigInteger, primary_key=True))
    user_id: int = Field(foreign_key="users.id", ondelete="CASCADE")
    session_id: uuid.UUID | None = Field(
        default=None, foreign_key="auth_sessions.id", ondelete="CASCADE"
    )
    jti: uuid.UUID = Field(sa_column=Column(Uuid, nullable=False))
    replaced_by_jti: uuid.UUID | None = Field(
        default=None, sa_column=Column(Uuid, nullable=True)
    )
    expires_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
    revoked_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    created_at: datetime = Field(default_factory=now_utc, sa_column=created_at_column())

    __table_args__ = (
        UniqueConstraint("jti", name="uq_refresh_tokens_jti"),
        Index("ix_refresh_tokens_user", "user_id", "expires_at"),
    )


__all__ = ["AuthSession", "RefreshToken", "User"]
