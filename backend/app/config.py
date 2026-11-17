from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Semua pengaturan dibaca dari file .env (mirip process.env + dotenv di Express)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    PROJECT_NAME: str = "POC AHM Dashboard"
    DATABASE_URL: str
    FRONTEND_HOST: str = "http://localhost:5173"


settings = Settings()
