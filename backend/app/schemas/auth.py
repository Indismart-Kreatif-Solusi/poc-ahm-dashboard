from pydantic import Field, field_validator

from app.schemas.common import CredentialsModel, StrictModel


class LoginRequest(CredentialsModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("username")
    @classmethod
    def strip_username(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("username tidak boleh mengandung karakter NUL")
        return value.strip()

    @field_validator("password")
    @classmethod
    def reject_trailing_nul(cls, value: str) -> str:
        if value.endswith("\x00"):
            raise ValueError("password tidak boleh berakhir dengan karakter NUL")
        return value


class RefreshRequest(StrictModel):
    refresh_token: str = Field(min_length=1, max_length=1024)


class LogoutRequest(StrictModel):
    refresh_token: str = Field(min_length=1, max_length=1024)