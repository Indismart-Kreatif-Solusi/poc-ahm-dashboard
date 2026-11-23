"""merge legacy item branch

Menyatukan dua head yang sebelumnya bercabang: `b0bf3558e9fd` (buat tabel
item) dan `0002` (drop tabel item). Tidak ada perubahan skema di sini.

Revision ID: 0003
Revises: 0002, b0bf3558e9fd
Create Date: 2026-11-20 15:00:00

"""

revision = "0003"
down_revision = ("0002", "b0bf3558e9fd")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
