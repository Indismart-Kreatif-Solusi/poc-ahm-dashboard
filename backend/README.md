# Backend – POC AHM Dashboard

FastAPI + SQLModel + PostgreSQL + Alembic.

## Struktur

```
backend/
├── alembic/              # semua urusan migrasi database
│   ├── versions/         # file migrasi (dibuat otomatis oleh alembic)
│   ├── env.py            # menyambungkan alembic ke .env dan app/models.py
│   └── script.py.mako    # template file migrasi (tidak perlu diubah)
├── app/
│   ├── main.py           # entry point (≈ index.js di Express)
│   ├── config.py         # baca pengaturan dari .env
│   ├── database.py       # koneksi database
│   ├── models.py         # tabel + skema validasi
│   └── routes/
│       └── items.py      # contoh endpoint CRUD (≈ express.Router)
├── .env.example          # contoh isi .env
├── alembic.ini           # pengaturan alembic
└── pyproject.toml        # daftar dependency (≈ package.json)
```

## Menjalankan pertama kali

Semua perintah dijalankan dari folder `backend/`.

1. **Siapkan PostgreSQL** dan buat database kosong bernama `ahm_dashboard`.
   Kalau pakai Docker:
   ```bash
   docker run -d --name ahm-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=ahm_dashboard -p 5432:5432 postgres:16
   ```

2. **Buat file `.env`** dengan menyalin `.env.example`, lalu sesuaikan `DATABASE_URL`.

3. **Install dependency** (pilih salah satu):
   ```bash
   uv sync                      # kalau pakai uv
   ```
   ```bash
   python -m venv .venv
   .venv\Scripts\activate       # Windows (Mac/Linux: source .venv/bin/activate)
   pip install "fastapi[standard]" sqlmodel alembic "psycopg[binary]" pydantic-settings
   ```

4. **Buat migrasi pertama, lalu terapkan ke database:**
   ```bash
   alembic revision --autogenerate -m "buat tabel item"
   alembic upgrade head
   ```

5. **Jalankan server:**
   ```bash
   fastapi dev
   ```
   Buka http://localhost:8000/docs untuk mencoba API.

> Kalau pakai `uv`, awali perintah dengan `uv run`, contoh: `uv run alembic upgrade head`, `uv run fastapi dev`.

## Alur kerja Alembic sehari-hari

Setiap kali menambah atau mengubah tabel di `app/models.py`:

```bash
alembic revision --autogenerate -m "tambah tabel sales"   # 1. buat file migrasi
# 2. buka file baru di alembic/versions/, cek isinya masuk akal
alembic upgrade head                                       # 3. terapkan ke database
```

Perintah lain yang berguna:

| Perintah | Fungsi |
|---|---|
| `alembic current` | lihat database sedang di versi migrasi mana |
| `alembic history` | lihat daftar semua migrasi |
| `alembic downgrade -1` | batalkan 1 migrasi terakhir |

Aturan penting: jangan edit/hapus file migrasi yang sudah dijalankan di database orang lain (rekan tim, server). Kalau ada yang salah, buat migrasi baru.

## Menambah fitur baru (contoh: sales)

1. Tambah class tabel di `app/models.py` (`class Sales(SQLModel, table=True)`).
2. Buat `app/routes/sales.py` dengan meniru `items.py`.
3. Daftarkan di `app/main.py`: `app.include_router(sales.router, prefix="/api")`.
4. Jalankan `alembic revision --autogenerate ...` lalu `alembic upgrade head`.
