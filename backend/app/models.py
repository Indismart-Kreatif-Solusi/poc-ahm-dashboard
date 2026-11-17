from datetime import datetime, timezone

from sqlmodel import Field, SQLModel

class Item(SQLModel, table=True):
    """Contoh tabel. Ganti/tambah sesuai kebutuhan dashboard."""

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=255)
    description: str | None = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ItemCreate(SQLModel):
    """Bentuk body JSON untuk membuat/mengubah item."""

    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)
