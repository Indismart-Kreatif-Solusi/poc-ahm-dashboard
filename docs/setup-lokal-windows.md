# Setup Lokal Windows (Tanpa Docker)

> **Diuji:** 7 Desember 2026 · Windows 11 · PostgreSQL 17.6 native · Python 3.13 · uv 0.13.10
> **Konteks:** instruksi resmi repo memakai `docker-compose` untuk service `db`. Di mesin ini Docker tidak terpasang, jadi semua langkah dipetakan ke PostgreSQL native.

---

## 1. Padanan perintah Docker → Windows native

| Perintah asli (dengan Docker) | Padanan Windows native | Status |
| :--- | :--- | :---: |
| `docker-compose up -d --wait db` | PostgreSQL 17 sudah terpasang sebagai Windows service `postgresql-x64-17` (automatic, port 5432) | ✅ tidak perlu tindakan |
| `POSTGRES_USER=postgres POSTGRES_PASSWORD=postgres ...` | Pakai role khusus `ahm_user`, bukan `postgres` | ✅ sudah dibuat |
| `uv run alembic upgrade head` | Sama, tidak berubah | ✅ jalan |
| `uv run python -m app.seed` | Sama, tidak berubah | ✅ jalan |
| `uv run fastapi dev` | Sama, tidak berubah | ✅ jalan |
| `uv run --env-file .env --script tools/.../playground.py` | Perlu `.env` di root; `--reload` sudah tidak wajib setelah commit `7aaa5d4` (lihat §4) | ✅ jalan |

**Intinya: Docker tidak dibutuhkan sama sekali.** Yang dibutuhkan cuma satu PostgreSQL yang bisa diakses di `127.0.0.1:5432`, dan itu sudah ada.

---

## 2. Kondisi database yang terpasang

```
Service   : postgresql-x64-17  (Running, Automatic)
Versi     : PostgreSQL 17.6 (x86_64-windows)
Port      : 5432
Role app  : ahm_user  (login, bukan superuser, bukan createdb)
Database  : ahm_dashboard  (owner: ahm_user)
Migrasi   : alembic c6evt0001
Isi       : zones=5  cameras=6  users=2  detections=16
```

Role `postgres` di instance ini **memakai password lain** (bukan `postgres` seperti default container). Karena itu, semua perintah yang menyebut `-U postgres` akan gagal. Gunakan `ahm_user`.

```powershell
# kredensial diambil dari backend/.env, jangan ditulis di sini
$pw = ((Get-Content backend\.env | Where-Object { $_ -match '^POSTGRES_PASSWORD=' }) -replace '^POSTGRES_PASSWORD=','')
$env:PGPASSWORD = $pw
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U ahm_user -d ahm_dashboard -h localhost -p 5432
```

`psql.exe` tidak ada di `PATH`. Pakai path lengkap `C:\Program Files\PostgreSQL\17\bin\psql.exe`, atau tambahkan folder itu ke `PATH`.

### Kalau database harus dibuat dari nol

`ahm_user` bukan superuser dan tidak punya hak `CREATEDB`, jadi pembuatan role/database butuh user admin PostgreSQL sekali saja:

```powershell
$psql = "C:\Program Files\PostgreSQL\17\bin\psql.exe"
& $psql -U postgres -d postgres -h localhost -p 5432
# lalu di prompt psql:
#   CREATE ROLE ahm_user LOGIN PASSWORD '<password>';
#   CREATE DATABASE ahm_dashboard OWNER ahm_user;
```

Setelah itu `alembic upgrade head` dan `python -m app.seed` bisa dijalankan sebagai `ahm_user`.

---

## 3. Menjalankan backend

Dari folder `backend/`:

```powershell
uv sync --locked --python 3.13

# hanya untuk database kosong
uv run --locked --no-sync alembic upgrade head
uv run --locked --no-sync python -m app.seed

# jalankan server
uv run --locked --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8000 `
  --reload --no-access-log --log-level info --ws none
```

`uv run fastapi dev` juga jalan dan setara (sudah diuji: `/health` 200, login 200, SSE 200).

### ⚠️ `--reload` wajib di Windows

Tanpa `--reload`, uvicorn memakai `ProactorEventLoop` (lihat `uvicorn/loops/asyncio.py`) dan `psycopg` async langsung menolak:

```
psycopg.InterfaceError: Psycopg cannot use the 'ProactorEventLoop' to run in async mode.
```

Akibatnya `GET /api/v1/cameras/event-counts/stream` balas **503 "Listener stream belum siap"**. Dengan `--reload`, uvicorn jalan sebagai subprocess dan memakai `SelectorEventLoop`, sehingga SSE normal. Ini hanya masalah Windows dev; di Linux/Docker tidak terjadi.

---

## 4. Menjalankan Event Counts Playground

Sumber: branch `temp/event-counts-playground` (folder `tools/event-counts-playground/`, 4 file). Catatan: nama branch-nya **`temp/event-counts-playground`**, bukan `event-counts-playground`.

Playground adalah server kecil di port 8088 yang meneruskan ke API (`127.0.0.1:8000`) dan menulis langsung ke PostgreSQL.

### 4.1 Siapkan `.env` di root proyek

Perintah asli `uv run --env-file .env` membaca `.env` **relatif terhadap working directory**, yaitu root proyek. File itu belum ada, jadi harus dibuat (sudah dibuat di mesin ini, isinya diturunkan dari `backend/.env`).

Variabel yang wajib ada:

| Variabel | Nilai untuk Windows native | Kenapa |
| :--- | :--- | :--- |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | sama dengan `backend/.env` | playground menulis langsung ke DB |
| `POSTGRES_HOST` | `127.0.0.1` | di Docker berisi `db`; di native harus loopback |
| `POSTGRES_PORT` | `5432` | port PostgreSQL native, bukan 5433 milik container |
| `PLAYGROUND_API_URL` | `http://127.0.0.1:8000` | target API |
| `PLAYGROUND_PORT` | `8088` | port UI playground |
| `PLAYGROUND_TEST_USER` | `viewer` | dipakai `smoke.py` |
| `PLAYGROUND_TEST_PASSWORD` | sama dengan `VIEWER_PASSWORD` | dipakai `smoke.py` |

Dua jebakan yang sempat bikin gagal:

1. **Nilai berspasi harus dikutip.** `PROJECT_NAME=POC AHM Dashboard` tanpa kutip membuat `uv --env-file` menolak seluruh file: `Failed to parse environment file .env at position 4`. Tulis `PROJECT_NAME="POC AHM Dashboard"`.
2. **`POSTGRES_HOST=db` tidak bisa dipakai.** Nilai itu hanya valid di dalam network Docker. Playground juga menolak host non-loopback secara eksplisit (`loopback()` di `playground.py`), jadi harus `127.0.0.1`.

`.env` di root sudah masuk `.gitignore`, jadi aman tidak ter-commit.

### 4.2 Jalankan

```powershell
# dari root proyek
uv run --locked --no-sync --env-file .env --script tools/event-counts-playground/playground.py
```

Kalau `--script` bermasalah (butuh unduh dependensi inline), jalankan pakai venv backend yang dependensinya sudah lengkap:

```powershell
backend\.venv\Scripts\python.exe tools\event-counts-playground\playground.py
```

Buka `http://127.0.0.1:8088`.

Kalau muncul `ERROR: [Errno 10048] ... address ('127.0.0.1', 8088)`, berarti masih ada playground dari sesi sebelumnya yang memegang port:

```powershell
Get-NetTCPConnection -LocalPort 8088 -State Listen |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

### 4.3 ProactorEventLoop — sudah diperbaiki di kode

> **Status:** selesai di commit `7aaa5d4` (branch `temp/event-counts-playground`). Bagian ini disimpan sebagai catatan supaya bug-nya tidak ditemukan ulang.

Dulu `playground.py` memanggil `uvicorn.run(app, ...)` yang default-nya `loop="auto"` → `ProactorEventLoop` di Windows. Akibatnya `POST /api/detections` selalu balas **503 "Penyimpanan gagal"** karena `psycopg.AsyncConnection` tidak bisa jalan, walaupun UI playground terlihat normal.

Sekarang blok `__main__` memanggil `serve()` langsung dengan `SelectorEventLoop` di Windows:

```python
if __name__ == "__main__":
    import asyncio
    import sys

    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=int(os.getenv("PLAYGROUND_PORT", "8088")),
        proxy_headers=False, access_log=False, ws="none",
    ))
    if sys.platform == "win32":
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        server.run()
```

`--reload` **sudah tidak dibutuhkan** untuk playground. (Backend tetap butuh `--reload`, karena kodenya tidak ikut diubah.)

Yang **tidak** menolong, kalau nanti muncul variasi masalah serupa:

| Pendekatan | Hasil |
| :--- | :--- |
| `asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())` | tidak menolong — uvicorn memanggil `asyncio.run(..., loop_factory=...)` eksplisit, policy global diabaikan |
| `uvicorn.run(..., loop="asyncio")` | tetap `ProactorEventLoop` — di Windows `"asyncio"` memang memetakan ke Proactor |
| Menjalankan dengan `--reload` | berhasil, karena subprocess membuat `use_subprocess=True` → Selector |

Detail lengkap bug ini ada di [`laporan-uji-playground.md`](./laporan-uji-playground.md) §3.

### 4.4 Uji otomatis

```powershell
cd tools\event-counts-playground
backend\..\..\.venv\Scripts\python.exe smoke.py
```

Hasil di mesin ini:

```
PASS: initial snapshots, cross-origin rejection, committed detection increments counts
PASS: zone B changes the unfiltered stream but not zone A
PASS: reconnect snapshot includes a detection committed while disconnected
```

`smoke.py` **menulis data sungguhan** ke tabel `detections` (dengan `description = 'Event Counts Playground'`). Bersihkan setelah selesai:

```sql
DELETE FROM detections WHERE description = 'Event Counts Playground';
```

---

## 5. Ringkasan perbedaan Windows vs Docker

| Hal | Docker (acuan repo) | Windows native (di sini) |
| :--- | :--- | :--- |
| Host DB | `db` (nama service) | `127.0.0.1` |
| Port DB | `5433` (host) → `5432` (container) | `5432` langsung |
| Role DB | `postgres` / `postgres` | `ahm_user` / sesuai `backend/.env` |
| `POSTGRES_HOST` di `.env` | `db` | `127.0.0.1` atau `localhost` |
| Event loop uvicorn | `SelectorEventLoop` (default Linux) | `ProactorEventLoop` → backend **wajib `--reload`**; playground sudah diperbaiki di kode |
| Menjalankan DB | `docker-compose up -d db` | Windows service, sudah otomatis |
| Playground | `--script` biasa | `--script` atau venv backend (tanpa `--reload`) |

Tidak ada perubahan kode backend yang dibutuhkan. Semua perbedaan murni konfigurasi lingkungan.
