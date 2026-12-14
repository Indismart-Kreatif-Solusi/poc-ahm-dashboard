from datetime import time
from functools import cached_property
from re import fullmatch, search
from urllib.parse import urlsplit

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

from app.core.username import username_key


class Settings(BaseSettings):
    """Variabel environment diprioritaskan daripada nilai dari file .env."""

    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    PROJECT_NAME: str = "POC AHM Dashboard"
    POSTGRES_USER: str = Field(min_length=1)
    POSTGRES_PASSWORD: str = Field(min_length=1)
    POSTGRES_DB: str = Field(min_length=1)
    POSTGRES_HOST: str = Field(min_length=1)
    POSTGRES_PORT: int = Field(ge=1, le=65535)
    FRONTEND_HOST: str = "http://localhost:5173"

    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_SECONDS: int | str = Field(
        default=3600, union_mode="left_to_right"
    )
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = ""
    VIEWER_USERNAME: str = ""
    VIEWER_PASSWORD: str = ""
    VIOLATIONS_NIGHT_SHIFT_START: str | None = None
    VIOLATIONS_NIGHT_SHIFT_END: str | None = None
    PREDICTIONS_BAND_PCT: int | str = Field(default=8, union_mode="left_to_right")
    DETECTION_MEDIA_BASE_URL: str = ""

    def require_detection_media_base_url(self) -> str:
        """Read the public object prefix at API startup, not at Alembic or seed."""
        value = self.DETECTION_MEDIA_BASE_URL
        try:
            if len(value) > 500 or search(r"[\s\x00-\x1f\x7f-\x9f?#\\]|%(?![0-9a-fA-F]{2})", value):
                raise ValueError
            parts = urlsplit(value)
            if (
                parts.scheme != "https" or not parts.hostname
                or "@" in parts.netloc or parts.netloc.endswith(":") or parts.port == 0
            ):
                raise ValueError
            url = HttpUrl(value)
            host = url.host
            if not host or (
                not host.startswith("[")
                and not all(
                    fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                    for label in host.removesuffix(".").split(".")
                )
            ):
                raise ValueError
        except ValueError:
            raise ValueError("DETECTION_MEDIA_BASE_URL wajib berupa prefix URL HTTPS yang valid") from None
        return str(url).rstrip("/")

    @cached_property
    def violations_night_shift(self) -> tuple[time, time] | None:
        """Validasi jadwal saat startup API, bukan saat Alembic atau seed."""
        start = self.VIOLATIONS_NIGHT_SHIFT_START
        end = self.VIOLATIONS_NIGHT_SHIFT_END
        if not start and not end:
            return None
        if not start or not end:
            raise ValueError(
                "VIOLATIONS_NIGHT_SHIFT_START dan VIOLATIONS_NIGHT_SHIFT_END "
                "harus sama-sama diisi atau dikosongkan"
            )
        for name, value in (
            ("VIOLATIONS_NIGHT_SHIFT_START", start),
            ("VIOLATIONS_NIGHT_SHIFT_END", end),
        ):
            if not fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
                raise ValueError(f"{name} harus berformat HH:MM (WIB)")
        if start == end:
            raise ValueError(
                "VIOLATIONS_NIGHT_SHIFT_START dan VIOLATIONS_NIGHT_SHIFT_END harus berbeda"
            )
        return time.fromisoformat(start), time.fromisoformat(end)

    @cached_property
    def predictions_band_pct(self) -> int:
        """Validasi pita tampilan saat startup API, bukan saat Alembic atau seed."""
        band = self.PREDICTIONS_BAND_PCT
        if not isinstance(band, int) or not 0 <= band <= 100:
            raise ValueError("PREDICTIONS_BAND_PCT harus berupa bilangan bulat 0–100")
        return band

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB,
        )

    def validate_auth(self) -> None:
        """Validasi konfigurasi token saat API startup, bukan saat Alembic atau seed."""
        if not self.JWT_SECRET.strip():
            raise ValueError("JWT_SECRET wajib diisi di .env")
        if len(self.JWT_SECRET) < 32:
            raise ValueError("JWT_SECRET minimal 32 karakter")
        if self.JWT_ALGORITHM not in {"HS256", "HS384", "HS512"}:
            raise ValueError("JWT_ALGORITHM harus HS256, HS384, atau HS512")
        if (
            not isinstance(self.ACCESS_TOKEN_EXPIRE_SECONDS, int)
            or self.ACCESS_TOKEN_EXPIRE_SECONDS <= 0
        ):
            raise ValueError(
                "ACCESS_TOKEN_EXPIRE_SECONDS harus berupa bilangan bulat positif"
            )

    def validate_seed(self) -> None:
        """Validasi kredensial akun bootstrap, tanpa memerlukan pengaturan token."""
        required = {
            "ADMIN_USERNAME": self.ADMIN_USERNAME,
            "ADMIN_PASSWORD": self.ADMIN_PASSWORD,
            "VIEWER_USERNAME": self.VIEWER_USERNAME,
            "VIEWER_PASSWORD": self.VIEWER_PASSWORD,
        }
        missing = [name for name, value in required.items() if not value.strip()]
        if missing:
            raise ValueError(f"{', '.join(missing)} wajib diisi di .env")
        for name, value in (
            ("ADMIN_USERNAME", self.ADMIN_USERNAME),
            ("VIEWER_USERNAME", self.VIEWER_USERNAME),
        ):
            if len(value.strip()) > 50:
                raise ValueError(f"{name} maksimal 50 karakter")
            if "\0" in value:
                raise ValueError(f"{name} tidak boleh mengandung karakter NUL")
        for name, value in (
            ("ADMIN_PASSWORD", self.ADMIN_PASSWORD),
            ("VIEWER_PASSWORD", self.VIEWER_PASSWORD),
        ):
            if len(value) > 200:
                raise ValueError(f"{name} maksimal 200 karakter")
            if value.endswith("\0"):
                raise ValueError(f"{name} tidak boleh berakhir dengan karakter NUL")
        if username_key(self.ADMIN_USERNAME.strip()) == username_key(self.VIEWER_USERNAME.strip()):
            raise ValueError("ADMIN_USERNAME dan VIEWER_USERNAME harus berbeda")


settings = Settings()  # pyright: ignore[reportCallIssue]
