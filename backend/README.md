# Backend – POC AHM Dashboard

FastAPI + SQLModel + PostgreSQL + Alembic.

## Status API

[OpenAPI](http://localhost:8000/openapi.json) sebagai rujukan kontrak.

| Kode | Metode   | Path                           | Akses                                        |
| ---- | -------- | ------------------------------ | -------------------------------------------- |
| A1   | `POST`   | `/api/v1/auth/login`           | Publik                                       |
| A2   | `POST`   | `/api/v1/auth/refresh`         | Refresh token, tanpa bearer                  |
| A3   | `POST`   | `/api/v1/auth/logout`          | Bearer dan refresh token dari sesi yang sama |
| A4   | `GET`    | `/api/v1/auth/me`              | `admin`, `viewer`                            |
| Z1   | `GET`    | `/api/v1/zones`                | `admin`, `viewer`                            |
| Z2   | `POST`   | `/api/v1/zones`                | `admin`                                      |
| Z3   | `PUT`    | `/api/v1/zones/{zone_id}`      | `admin`                                      |
| Z4   | `DELETE` | `/api/v1/zones/{zone_id}`      | `admin`                                      |
| C1   | `GET`    | `/api/v1/cameras`              | `admin`, `viewer`                            |
| C2   | `POST`   | `/api/v1/cameras`              | `admin`                                      |
| C3   | `PUT`    | `/api/v1/cameras/{camera_id}`  | `admin`                                      |
| C4   | `DELETE` | `/api/v1/cameras/{camera_id}`  | `admin`                                      |
| C6   | `GET`    | `/api/v1/cameras/event-counts` | `admin`, `viewer`                            |
| —    | `GET`    | `/health`                      | Publik                                       |

## Menjalankan backend secara lokal

Lingkungan acuan proyek: **Python 3.13**,
**uv 0.11.13**, dan **PostgreSQL 16**.

### Konfigurasi lokal

Salin [`.env.example`](.env.example) ke `.env`, lalu sesuaikan nilainya:

| Variabel                                                             | Keterangan                                                                                                                                                                   |
| -------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST` | Nilai koneksi mentah, bukan `DATABASE_URL`. Kata sandi database wajib tidak kosong.                                                                                          |
| `POSTGRES_PORT`                                                      | Gunakan port server lokal. Template memakai `5433`; port standar PostgreSQL adalah `5432`.                                                                                   |
| `FRONTEND_HOST`                                                      | Origin frontend yang diizinkan CORS, termasuk skema dan port. Untuk Next.js pada port standar, gunakan `http://localhost:3000`, bukan `http://localhost:5173` dari template. |
| `JWT_SECRET`                                                         | Rahasia acak minimal 32 karakter, wajib untuk menjalankan API.                                                                                                               |
| `JWT_ALGORITHM`                                                      | Default `HS256`; pilihan lain `HS384` dan `HS512`.                                                                                                                           |
| `ACCESS_TOKEN_EXPIRE_SECONDS`                                        | Masa berlaku access token dalam detik; default `3600`.                                                                                                                       |
| `ADMIN_USERNAME`, `VIEWER_USERNAME`                                  | Username seed. Keduanya harus berbeda setelah spasi tepi dan kapitalisasi diabaikan.                                                                                         |
| `ADMIN_PASSWORD`, `VIEWER_PASSWORD`                                  | Wajib untuk seed, bukan untuk menjalankan API. Tidak boleh kosong atau hanya spasi, maksimal 200 karakter, dan tidak boleh berakhir dengan NUL.                              |

### Instalasi dan startup

1. **Instal dependensi.**

   ```bash
   uv sync --locked --python 3.13
   ```

2. **Khusus database baru yang dipastikan kosong**, terapkan migrasi dan seed
   data awal (floor, zona, kamera, akun admin, dan viewer). Lewati kedua
   perintah ini untuk database yang sudah ada.

   ```bash
   uv run --locked --no-sync alembic upgrade head && \
   uv run --locked --no-sync python -m app.seed
   ```

   Perubahan konfigurasi seed tidak merotasi kredensial atau mengubah peran
   dan status akun yang sudah ada.

3. **Jalankan server.**

   ```bash
   uv run --locked --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --no-access-log --log-level info --ws none
   ```

   Base URL lokal: `http://localhost:8000`.

## Pengujian

Contoh uji unit yang tidak memerlukan PostgreSQL:

```bash
uv run --locked --no-sync pytest -q tests/test_core.py
```

### Pengujian integrasi PostgreSQL

Jalankan dari `backend/`.

```bash
uv run --locked --no-sync python scripts/test_integration.py
uv run --locked --no-sync python scripts/test_integration.py -q tests/test_auth_api.py::test_login_and_me
```

## Catatan operasional

### Sesi dan batas permintaan

- Refresh merotasi token tanpa _grace period_. Simpan token penerus sebelum
  refresh berikutnya. Refresh paralel atau retry setelah respons hilang bisa
  terdeteksi sebagai reuse dan mencabut sesi terkait, bukan sesi login lain.
  Permintaan yang sudah berjalan tidak dibatalkan.
- Logout mencabut sesi bearer yang digunakan. Refresh token lama yang
  bertanda tangan valid, termasuk yang kedaluwarsa, hanya dapat dipakai
  bersama bearer valid dari sesi yang sama.
- Sesi dan refresh token berakhir maksimal 8 jam sejak login awal. Cutover
  autentikasi mengharuskan login ulang. Pertahankan metadata sesi aktif;
  pembersihan metadata sesi yang berakhir belum dijadwalkan.
- Login dibatasi per proses dalam jendela berjalan 60 detik: 10 percobaan per
  pasangan IP dan username, serta 30 per IP (`423 ACCOUNT_LOCKED`). Batas
  reset saat restart. Image backend memakai satu worker; gunakan limiter
  bersama sebelum menambah proses atau replika. Body dibatasi 64 KiB.
- Kata sandi login yang berakhir dengan NUL ditolak (`400 VALIDATION_ERROR`).

### Menambah fitur

Tempatkan model di `app/models/` dan ekspor dari `app/models/__init__.py`.
Letakkan skema request di `app/schemas/` dan logika data di `app/services/`.
Gunakan `app/routes/zones.py` sebagai contoh router. Daftarkan router di
`app/main.py` dengan prefix `/api/v1` dan pasang dependency `CurrentUser`
atau `AdminUser` sesuai hak akses. Buat migrasi baru jika skema berubah.
