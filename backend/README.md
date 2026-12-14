# Backend – POC AHM Dashboard

FastAPI + SQLModel + PostgreSQL + Alembic.

## Status API

[OpenAPI](http://localhost:8000/openapi.json) sebagai rujukan kontrak.

| Kode | Metode   | Path                                  | Akses                                        |
| ---- | -------- | ------------------------------------- | -------------------------------------------- |
| A1   | `POST`   | `/api/v1/auth/login`                  | Publik                                       |
| A2   | `POST`   | `/api/v1/auth/refresh`                | Refresh token, tanpa bearer                  |
| A3   | `POST`   | `/api/v1/auth/logout`                 | Bearer dan refresh token dari sesi yang sama |
| A4   | `GET`    | `/api/v1/auth/me`                     | `admin`, `viewer`                            |
| Z1   | `GET`    | `/api/v1/zones`                       | `admin`, `viewer`                            |
| Z2   | `POST`   | `/api/v1/zones`                       | `admin`                                      |
| Z3   | `PUT`    | `/api/v1/zones/{zone_id}`             | `admin`                                      |
| Z4   | `DELETE` | `/api/v1/zones/{zone_id}`             | `admin`                                      |
| C1   | `GET`    | `/api/v1/cameras`                     | `admin`, `viewer`                            |
| C2   | `POST`   | `/api/v1/cameras`                     | `admin`                                      |
| C3   | `PUT`    | `/api/v1/cameras/{camera_id}`         | `admin`                                      |
| C4   | `DELETE` | `/api/v1/cameras/{camera_id}`         | `admin`                                      |
| C6   | `GET`    | `/api/v1/cameras/event-counts`        | `admin`, `viewer`                            |
| C6b  | `GET`    | `/api/v1/cameras/event-counts/stream` | `admin`, `viewer`                            |
| O1   | `GET`    | `/api/v1/occupancy/summary`           | `admin`, `viewer`                            |
| O2   | `GET`    | `/api/v1/occupancy/zones`             | `admin`, `viewer`                            |
| O3   | `GET`    | `/api/v1/occupancy/timeseries`        | `admin`, `viewer`                            |
| V1   | `GET`    | `/api/v1/violations/summary`         | `admin`, `viewer`                            |
| V2   | `GET`    | `/api/v1/violations/timeseries`      | `admin`, `viewer`                            |
| V3   | `GET`    | `/api/v1/violations/breakdown`       | `admin`, `viewer`                            |
| —    | `GET`    | `/health`                             | Publik                                       |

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

- `POST /api/v1/auth/refresh` menerima `{"refresh_token": "..."}` tanpa
  access token. Respons `data` berisi `access_token`, `refresh_token` baru,
  `token_type: "Bearer"`, dan `expires_in` (detik). Ganti pasangan token
  tersimpan sebelum refresh berikutnya; token lama dicabut tanpa _grace period_.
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

### Kode kamera (C2/C3)

Backend mengalokasikan `code` saat kamera dibuat, terlepas dari prefix
`name`. Kode yang sudah ada tidak berubah saat nama kamera diedit.

### Log Deteksi C6 (`GET /api/v1/cameras/event-counts`)

- `event_count` selalu angka: jumlah baris deteksi yang tersimpan dalam
  periode, bukan jumlah kejadian unik. Kamera offline tetap menampilkan
  hitungan.
- Filter `zone_id` menghitung berdasarkan zona yang tercatat pada deteksi.
  Baris menunjukkan zona yang dipilih dan mencakup kamera yang sekarang di
  zona itu atau punya deteksi yang cocok di sana. Tanpa filter, satu baris
  per kamera menjumlahkan semua zonanya dan menunjukkan lokasi sekarang.
- Batas periode mengikuti kalender WIB dengan akhir eksklusif. Periode
  yang mencakup sekarang berhenti pada waktu request. Baris dengan
  `detected_at` pada atau sesudah batas akhir tidak ikut dihitung.

### Stream C6 (`GET /api/v1/cameras/event-counts/stream`)

Stream mengirim snapshot `today` dengan kontrak yang sama seperti GET,
sebagai SSE (`text/event-stream`).

- Frame memakai `event: camera.event_counts.snapshot`; baris `data:` berisi
  envelope `ok(data)` yang identik dengan GET, tanpa `meta`. Setelah header
  200, stream hanya ditutup lewat EOF tanpa frame penutup khusus.
- Snapshot diperbarui pada penulisan terkait, saat timestamp deteksi yang
  sudah tersimpan mulai memenuhi cutoff, dan saat hari WIB berganti. Dua
  pemicu berbasis waktu itu tidak menunggu penulisan baru.
- Keepalive dikirim sebagai komentar SSE setiap 15 detik saat idle. Recheck
  sesi Bearer berjalan di sesi DB pendek setiap 15 detik; kegagalan atau
  kedaluwarsa `exp` menutup stream. Respons menyetel
  `Cache-Control: no-store, no-transform` dan `X-Accel-Buffering: no`.
- `zone_id` menerima `1..2_147_483_647` dan harus menunjuk zona aktif; zona
  yang tidak ada menghasilkan `404 NOT_FOUND` pada GET maupun stream.
  Parameter periode/tanggal ditolak pada stream (`400 VALIDATION_ERROR`).
- **Browser `EventSource` tidak dapat mengirim `Authorization`.** Gunakan
  `fetch` dengan `ReadableStream`/reader dan header Bearer. Jangan pernah
  menaruh access token di URL atau query string: token di URL tercatat di log
  proxy, riwayat, dan `Referer`.
- Klien harus menyambung ulang dengan backoff eksponensial saat EOF. Server
  mengirim EOF pada shutdown, kehilangan listener, recheck gagal, expiry, dan
  klien disconnect. Tidak ada resumption/`Last-Event-ID`.
- Writer eksternal tetap berwenang atas `cameras.is_online` dan
  `last_seen_at`. Kamera baru dimulai offline dan kamera nonaktif selalu
  tampil offline. Backend tidak menebak status dari umur heartbeat atau
  jumlah deteksi.

### Okupansi (O1–O3)

- Hitungan okupansi direset setiap pukul 00.00 WIB. Periode yang mencakup
  waktu saat ini berhenti pada waktu request (batas akhir eksklusif untuk
  deteksi). Tepat pukul 00.00 WIB, O3 menampilkan titik reset dengan okupansi,
  masuk, dan keluar bernilai nol jika periode mencakup hari ini. Periode
  yang sudah berakhir tidak mendapat titik tambahan.
- Status berdasarkan persentase kapasitas: Aman di bawah 85%, Waspada
  mulai 85%, dan Kritis mulai 90%.
  Status zona memakai rasio sebelum pembulatan.
- `peak: null` berarti tidak ada deteksi dalam cakupan periode maupun
  hitungan awal dari deteksi sebelumnya. Jika hanya ada deteksi `OUT` dan
  okupansi tetap nol, puncak bernilai `0`.
- Persentase perubahan bernilai `null` jika pembanding tidak tersedia atau
  nilainya nol. Tren 15 menit tidak membandingkan hari WIB yang berbeda.
  Periode 7/30 hari dibandingkan sampai hari dan jam yang sama; periode
  bulan berjalan tidak memiliki pembanding jika bulan sebelumnya terlalu pendek.
- `custom` yang mulai setelah hari ini ditolak (`400 VALIDATION_ERROR` pada
  `start_date`). Rentang yang sudah mulai dihitung sampai waktu request jika
  belum berakhir. O3 memakai bucket per jam untuk maksimal dua tanggal WIB
  inklusif, atau per hari untuk rentang yang lebih panjang, kecuali granularity
  ditentukan secara eksplisit.

### Pelanggaran (V1–V3)

- `period` menerima `today` (default), `yesterday`, `last_7_days`,
  `last_30_days`, `this_month`, `last_month`, atau `custom`. Untuk `custom`,
  kirim `start_date` dan `end_date` (`YYYY-MM-DD`), maksimal 90 tanggal WIB
  inklusif. Hitungan memakai `detected_at` sesuai kalender WIB; batas akhir
  eksklusif dan tidak melewati waktu request.
- Satu pelanggaran adalah satu baris deteksi, bukan satu orang atau insiden
  unik. `restricted_zone` (Masuk zona terlarang) dan `safety_line` (Lewat
  batas aman) tetap ditampilkan ketika hitungannya nol. Filter `zone_id`
  memakai zona pada deteksi, bukan lokasi kamera saat ini. Riwayat tetap
  dihitung jika zona atau kamera nonaktif maupun jika kamera offline. Zona
  nonaktif yang masih ada bisa dipilih.
- **V1:** Ringkasan mencakup total, subjenis, perubahan terhadap periode
  pembanding, zona dan kamera dengan pelanggaran terbanyak, serta rasio per
  1.000 entri. `top_camera.zone_name` adalah lokasi kamera saat ini tanpa
  filter, atau nama zona yang dipilih saat memakai `zone_id`; label ini
  tidak mengubah atribusi kejadian. Perubahan bernilai `null` bila pembanding
  tidak tersedia atau bernilai nol, rasio bernilai `null` bila entri nol,
  dan `top_zone` serta `top_camera` bernilai `null` bila tidak ada pelanggaran.
- **V2:** `granularity` menerima `15m`, `hour`, atau `day`. Defaultnya `hour`
  untuk `today`, `yesterday`, dan `custom` hingga dua tanggal; lainnya `day`.
  Bucket kosong dihitung nol; bila periode belum berlangsung (mis. `today`
  tepat 00.00 WIB), `series` kosong. `include_entries=true` menambahkan
  hitungan baris `people_flow` dengan arah `IN` (termasuk nol) per bucket,
  bukan `IN` dikurangi `OUT`. Field `entries` tidak dikirim secara default.
  `last_24h_total` dihitung dari 24 jam sebelum waktu request, terlepas dari
  periode yang dipilih. `peak` memilih bucket terawal jika seri, atau
  `null` jika tidak ada pelanggaran. `top_zones` memuat hingga tiga zona
  dalam periode, diurutkan berdasarkan hitungan terbanyak lalu ID terkecil.
  Bucket memakai acuan tetap UTC+07:00. Untuk data sebelum 1964, offset
  historis `Asia/Jakarta` dapat membuat batas bucket tidak sejajar dengan
  tengah malam setempat.
  Isi `VIOLATIONS_NIGHT_SHIFT_START` dan `VIOLATIONS_NIGHT_SHIFT_END`
  dengan jam WIB (`HH:MM`) untuk menandai `shift: "shift_night"` pada
  bucket `15m` dan `hour`, termasuk bucket kosong. Penanda mengikuti jam
  mulai bucket: batas mulai inklusif, batas akhir eksklusif; jadwal boleh
  melintasi tengah malam. Bucket harian atau di luar jadwal tetap `shift: null`.
  Kosongkan keduanya untuk menonaktifkan penanda. Jam yang sama, format
  tidak valid, atau hanya satu jam terisi ditolak saat startup API, tetapi
  tidak menghambat Alembic atau seed. Untuk Compose produksi, isi variabel
  di `.env` pada root deployment (bukan `backend/.env`). CI/CD membuat file
  ini dari secret `PROD_ENV` untuk produksi atau `STAGING_ENV` untuk staging.
  Jalankan ulang backend setelah mengubah jadwal (buat ulang container jika
  memakai `env_file` Compose). Semua grafik, termasuk laporan historis,
  memakai jadwal terbaru; jam shift tidak mengubah hitungan atau ringkasan.
- **V3:** `group_by=type|zone|camera` wajib. Persentase memakai total periode
  dan filter yang sama; pengelompokan zona dan kamera hanya memuat grup yang
  punya pelanggaran, tanpa batas jumlah grup.

### Menambah fitur

Tempatkan model di `app/models/` dan ekspor dari `app/models/__init__.py`.
Letakkan skema request di `app/schemas/` dan logika data di `app/services/`.
Gunakan `app/routes/zones.py` sebagai contoh router. Daftarkan router di
`app/main.py` dengan prefix `/api/v1` dan pasang dependency `CurrentUser`
atau `AdminUser` sesuai hak akses. Buat migrasi baru jika skema berubah.
