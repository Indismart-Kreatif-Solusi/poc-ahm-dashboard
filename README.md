# POC AHM Safety Dashboard

Repositori resmi untuk **Proof of Concept (POC) Dashboard Keselamatan & Okupansi AHM**.

---

## 📌 Status Pengerjaan (Progress Tracker)

Untuk memantau progress pengerjaan slicing UI/UX dan fitur issue saat ini, silakan baca dokumen berikut:

👉 **[Buka Dokumen Progress Lengkap (PROGRESS.md)](./PROGRESS.md)**

---

## 📂 Struktur Repositori

```
poc-ahm-dashboard/
├── PROGRESS.md       # Catatan kemajuan pengerjaan fitur & slicing UI
├── frontend/         # Aplikasi Web Dashboard (Next.js 16 + Tailwind CSS v4)
└── backend/          # Layanan Backend & API
```

## 🚀 Menjalankan Frontend

```bash
cd frontend
npm install
npm run dev
```

Dashboard dapat diakses di: `http://localhost:3000`
=======

## Menjalankan Aplikasi dengan Docker Compose

Seluruh layanan aplikasi (**Frontend Next.js**, **Backend FastAPI**, dan **Database PostgreSQL**) dapat dijalankan secara bersamaan dalam satu jaringan terisolasi menggunakan Docker Compose.

### Prasyarat

- **Windows / macOS:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) terpasang dan dalam status _Running_.
- **Linux:** Docker Engine beserta plugin `docker compose` (`docker compose version`).
- Pastikan port `3000`, `8000`, dan `5432` di laptop tidak sedang dipakai oleh aplikasi lain.

---

### 1. Konfigurasi Environment

Salin file template `.env.example` menjadi `.env` di root repositori sebelum menjalankan container pertama kali:

```bash
# Linux / macOS / Git Bash
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

Sebelum `docker compose up`, sesuaikan konfigurasi PostgreSQL di `.env`.
Isi `JWT_SECRET` dengan rahasia acak minimal 32 karakter dan setel
`DETECTION_MEDIA_BASE_URL` ke prefix HTTPS media deteksi.

Startup backend menjalankan migrasi, tetapi tidak melakukan seed otomatis.
Jika database baru memerlukan akun dan data awal, isi kredensial admin dan
viewer untuk seed dan ikuti [langkah penyiapan backend](backend/README.md#docker-compose).

---

### 2. Perintah Operasional Utama

Semua perintah di bawah ini dijalankan dari **folder root repositori** (`poc-ahm-dashboard/`):

#### Menjalankan Aplikasi (`up`)

Membangun image dan menjalankan seluruh service di background (_detached mode_):

```bash
docker compose up -d --build
```

Jika hanya ingin menjalankan **Frontend** saja (misal saat mengembangkan UI dengan `NEXT_PUBLIC_USE_MOCK=true`):

```bash
docker compose up -d --build frontend
```

#### Melihat Log Aplikasi (`logs`)

Memantau log secara _real-time_ untuk keperluan debugging:

```bash
# Log seluruh service
docker compose logs -f

# Log service tertentu (frontend / backend / db)
docker compose logs -f frontend
docker compose logs -f backend
```

_(Tekan `Ctrl + C` untuk keluar dari tampilan log tanpa mematikan container)._

#### Build Ulang Tanpa Cache (`rebuild`)

Jalankan perintah ini apabila Anda mengubah variabel `NEXT_PUBLIC_*` di file `.env`, mengubah `Dockerfile`, atau menambahkan dependensi baru di `package.json` / `requirements.txt`:

```bash
docker compose build --no-cache && docker compose up -d
```

#### Menghentikan Aplikasi (`down`)

Mematikan dan menghapus container serta jaringan sementara. **Data di database tetap tersimpan aman** di dalam Docker volume (`ahm_dashboard_pgdata`):

```bash
docker compose down
```

> **Peringatan Reset Database:** Hanya gunakan perintah `docker compose down -v` apabila Anda benar-benar ingin menghapus seluruh isi database dan memulai ulang dari awal.

---

### 3. Akses Layanan

Setelah status seluruh container aktif (`docker compose ps`), aplikasi dapat diakses melalui:

| Layanan                   | URL / Alamat               | Keterangan                                                  |
| :------------------------ | :------------------------- | :---------------------------------------------------------- |
| **Frontend Dashboard**    | http://localhost:3000      | Antarmuka utama Next.js                                     |
| **Backend API (Swagger)** | http://localhost:8000/docs | Dokumentasi & pengujian endpoint FastAPI                    |
| **PostgreSQL Database**   | `localhost:5432`           | User: `postgres` \| Pass: `postgres` \| DB: `ahm_dashboard` |

---

### 4. Catatan Pengembangan & Persistensi Data

- **Persistensi Database:** Data PostgreSQL disimpan pada named volume `ahm_dashboard_pgdata`. Container database dapat dimatikan (`docker compose down`) maupun di-rebuild tanpa menghilangkan data tabel atau hasil migrasi Alembic.
- **Auto-Reload Kode:** Perubahan kode pada folder `backend/app/` akan otomatis me-reload server FastAPI tanpa perlu rebuild container.
