"""drop legacy item table

Tabel `item` adalah sisa model contoh dari template awal dan sudah tidak
dipakai. Memakai IF EXISTS supaya aman untuk database baru (yang tidak
pernah punya tabel item) maupun database lama.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-19 10:46:00

"""
from alembic import op


# revision identifiers, used by Alembic.
revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("DROP TABLE IF EXISTS item")


def downgrade():
    # Tabel contoh tidak dibuat ulang; tidak ada data penting di dalamnya.
    pass
