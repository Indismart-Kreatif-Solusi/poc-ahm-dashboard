# Backend – POC AHM Dashboard

FastAPI + SQLModel + PostgreSQL + Alembic.

## Menjalankan backend

Lingkungan acuan: Python 3.13, uv 0.11.13, PostgreSQL 16.

### Docker Compose

Dari root repo, salin [`.env.example`](../.env.example) ke `.env`. Atur
`POSTGRES_USER`, `POSTGRES_PASSWORD`, dan `POSTGRES_DB`. Isi juga
`JWT_SECRET` dan `DETECTION_MEDIA_BASE_URL` sebelum menjalankan Compose.
Pastikan volume `ahm_dashboard_pgdata` baru atau sudah diverifikasi untuk
konfigurasi ini; mengganti nama proyek Compose saja tidak mengisolasi volume.

```bash
docker compose up -d --build db backend
```

Backend menjalankan `alembic upgrade head`, tanpa seed.
Jika perlu seed pada database baru, isi kredensial seed sebelum `up`,
lalu jalankan `docker compose exec -T backend python -m app.seed`.

Di jaringan Compose, backend memakai `db:5432`. Port host mengikuti
`POSTGRES_PORT` (default `5432`) dan `BACKEND_PORT` (default `8000`).

### Host dengan uv

Dari `backend/`, salin [`.env.example`](.env.example) ke `.env` dan atur
`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`,
dan `POSTGRES_PORT` sesuai server PostgreSQL yang sudah berjalan. Template
host memakai `5433`; bila memakai database dari Compose root, gunakan port
host yang dipublikasikan, bukan hostname `db`.

Sebelum menjalankan `uvicorn`, isi `JWT_SECRET` dan
`DETECTION_MEDIA_BASE_URL` di `backend/.env`. Lihat
[Konfigurasi API dan seed](#konfigurasi-api-dan-seed) untuk format nilainya.

Pasang dependensi dari `backend/`:

```bash
uv sync --locked --python 3.13
```

Untuk database baru atau skema yang belum mutakhir, pastikan `.env` menunjuk
ke database yang benar, lalu jalankan migrasi. Lewati langkah ini jika skema
sudah di `head`.

```bash
uv run --locked --no-sync alembic upgrade head
```

Untuk mengisi data awal pada database baru, isi kredensial seed di `backend/.env`
dan jalankan perintah berikut. Langkah ini opsional.

```bash
uv run --locked --no-sync python -m app.seed
```

Seed menambahkan lantai, zona, kamera, admin, dan viewer tanpa merotasi
kredensial atau mengubah peran/status akun yang sudah ada.

Setelah database siap, jalankan API dengan perintah yang sama untuk database
baru maupun yang sudah ada:

```bash
uv run --locked --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --no-access-log --ws none
```

### Konfigurasi API dan seed

| Variabel                                                     | Ketentuan                                                                                                                            |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------ |
| `JWT_SECRET`                                                 | Wajib untuk API; rahasia acak minimal 32 karakter, misalnya hasil `openssl rand -hex 32`.                                            |
| `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_SECONDS`               | `HS256` (default), `HS384`, atau `HS512`; umur access token berupa detik positif (default `3600`), dibatasi sisa umur sesi.          |
| `FRONTEND_HOST`                                              | Origin yang diizinkan CORS, termasuk skema dan port. Default Compose `http://localhost:3000`; template host `http://localhost:5173`. |
| `ADMIN_USERNAME`, `VIEWER_USERNAME`                          | Wajib untuk seed; maksimal 50 karakter setelah whitespace tepi dibuang, tanpa NUL, dan harus berbeda setelah pelipatan huruf ASCII.  |
| `ADMIN_PASSWORD`, `VIEWER_PASSWORD`                          | Wajib untuk seed; tidak boleh kosong, hanya whitespace, lebih dari 200 karakter, atau berakhir dengan NUL.                           |
| `DETECTION_MEDIA_BASE_URL`                                   | Wajib saat API startup. Prefix HTTPS publik snapshot dan thumbnail, maksimal 500 karakter, tanpa kredensial, query, atau fragmen. Tidak diperlukan oleh Alembic atau seed. |
| `PREDICTIONS_BAND_PCT`                                       | Pita tampilan P2, bukan interval statistik. Bilangan bulat `0..100`, default `8`.                                                    |
| `VIOLATIONS_NIGHT_SHIFT_START`, `VIOLATIONS_NIGHT_SHIFT_END` | Dua jam WIB `HH:MM` yang berbeda, atau kosongkan keduanya untuk menonaktifkan penanda. Jadwal boleh melintasi tengah malam.          |

Setel `DETECTION_MEDIA_BASE_URL` pada environment API sebelum deploy atau
restart, misalnya `https://bucket.s3.region.amazonaws.com/snapshots`.
Untuk deploy otomatis, isi juga di `STAGING_ENV` dan `PROD_ENV`. Backend
tidak menghubungi S3 saat startup.

## Pengujian

Dari `backend/` setelah `uv sync --locked --python 3.13`:

```bash
# Unit, tanpa PostgreSQL
uv run --locked --no-sync pytest -q tests/test_core.py

# Integrasi terfokus; runner membuat database Compose sementara
uv run --locked --no-sync python scripts/test_integration.py -q tests/test_auth_api.py::test_login_and_me
```

Hapus argumen setelah `scripts/test_integration.py` untuk seluruh suite.

## Status API

[OpenAPI lokal](http://localhost:8000/openapi.json) adalah daftar rute dan
parameter yang tersedia.

| Kode                | Rute di bawah `/api/v1`                                                 | Akses                                                                       |
| ------------------- | ----------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| A1–A2               | `POST /auth/login`, `POST /auth/refresh`                                | Tanpa bearer; refresh memerlukan refresh token                              |
| A3–A4               | `POST /auth/logout`, `GET /auth/me`                                     | `admin`, `viewer`; logout juga memerlukan refresh token dari sesi yang sama |
| Z1, C1              | `GET /zones`, `GET /cameras`                                            | `admin`, `viewer`                                                           |
| Z2–Z4, C2–C4        | `POST /zones`, `POST /cameras`; `PUT` atau `DELETE` pada rute dengan ID | `admin`                                                                     |
| C6, C6b             | `GET /cameras/event-counts`, `GET /cameras/event-counts/stream`         | `admin`, `viewer`                                                           |
| O1–O3, V1–V3, P1–P3 | `GET` untuk okupansi, pelanggaran, dan prediksi                         | `admin`, `viewer`                                                           |
| D1                  | `GET /detections`                                                      | `admin`, `viewer`                                                           |

`GET /health` di luar `/api/v1` dan tidak memerlukan autentikasi.

### Sesi dan batas permintaan

- **A2:** kirim `{"refresh_token":"..."}` tanpa bearer. `data` berisi
  `access_token`, `refresh_token` baru, `token_type: "Bearer"`, dan
  `expires_in` (detik). Jangan jalankan refresh paralel; simpan kedua token
  baru sekaligus. Refresh token lama langsung ditolak; mencoba memakainya
  lagi sebelum kedaluwarsa mencabut sesi. Refresh normal tidak mencabut
  access token sebelumnya. Sesi dan refresh token berakhir paling lambat
  8 jam sejak login. Request yang sudah lolos autentikasi tidak dibatalkan.
- **A3:** logout mencabut sesi dan mengembalikan `204`. Kirim bearer valid
  dan refresh token yang tercatat untuk sesi yang sama; refresh token boleh
  sudah dirotasi atau kedaluwarsa.
- **Login dan seed:** whitespace tepi username input dibuang, hanya huruf
  ASCII `A`–`Z` disamakan dengan `a`–`z`, dan ejaan tersimpan tidak diubah.
  Kata sandi tidak dipangkas; NUL di akhir kata sandi login ditolak dengan `400`.
- **Batas login:** per proses, 10 percobaan gagal atau berjalan per pasangan
  IP/username dan 30 per IP dalam 60 detik (`423 ACCOUNT_LOCKED`). Login
  sukses tidak menghabiskan kuota dan mereset kegagalan pasangan sebelumnya.
  Entri baru saat kapasitas penuh mendapat `503`; restart mengosongkan
  penghitung. Gunakan limiter bersama sebelum menambah worker atau replika.
- **Body:** maksimal 64 KiB (`413 PAYLOAD_TOO_LARGE`), termasuk preflight
  CORS. Jika belum lengkap setelah 5 detik pembacaan oleh aplikasi,
  `408 REQUEST_TIMEOUT` menutup koneksi HTTP/1.x. Ini bukan tenggat proxy
  atau durasi respons SSE.

## Perilaku monitoring

### Kamera dan log deteksi

- **C1:** filter memengaruhi daftar, bukan `meta.total`, `meta.online`,
  dan `meta.offline` yang tetap menghitung semua kamera.
- **C2/C3:** backend menetapkan `code` saat create dan mempertahankannya
  saat edit. Kamera baru offline. Status online memerlukan `is_active`
  dan `is_online`; backend tidak menebak status dari usia heartbeat.
  Writer status mengelola `is_online` dan `last_seen_at`.
- **ID:** filter zona C1/C6/C6b, C3/C4 `camera_id`, serta Z3/Z4 `zone_id`
  menerima `1..2_147_483_647`. ID tidak valid mendapat `400`; resource yang
  tidak ditemukan mendapat `404`. Filter zona C1/C6/C6b juga menolak zona
  nonaktif dengan `404`. Pada **body C2/C3**, zona tujuan yang tidak ada
  atau nonaktif mendapat `400`; C3 boleh mempertahankan zona nonaktifnya.
  Penghapusan kamera atau zona yang masih dirujuk mendapat `409`.
- **C6:** `event_count` menghitung baris, bukan kejadian unik. Kamera offline
  tetap mendapat angka (`0` bila tidak ada deteksi), bukan `null` seperti
  contoh publik. Tanpa filter, hitung per kamera dan tampilkan zona saat ini.
  Dengan `zone_id`, gunakan zona yang tercatat pada deteksi; sertakan kamera
  yang kini di zona itu atau punya deteksi yang cocok di sana.

### Riwayat deteksi (D1)

- Tanpa tanggal, daftar memakai hari ini WIB hingga sebelum waktu request.
  Untuk histori, kirim `start_date` dan `end_date` bersama (`YYYY-MM-DD`),
  maksimal 90 tanggal inklusif. Zona mengikuti event, bukan zona kamera
  saat ini; kamera dan zona nonaktif tetap dapat difilter.
- `q` mencari potongan nama kamera secara literal (abaikan kapitalisasi),
  ID numerik, atau kode `CE-<id>` / `SZ-<id>`. Gunakan `sort=detected_at`
  untuk urutan terlama; default `-detected_at`. ID memecah seri waktu dalam
  arah urutan yang sama.
- `meta.total` menghitung semua baris yang memenuhi filter sebelum
  pagination. `has_snapshot` memeriksa key snapshot asli, bukan thumbnail:
  untuk hitungan seluruh pelanggaran hari ini, jangan kirim filter ini.
  Halaman di luar hasil mengembalikan daftar kosong dengan total yang sama.
- Key snapshot atau thumbnail yang tidak ada menghasilkan URL `null`.
  URL yang dikembalikan bersifat publik dan tidak kedaluwarsa, bukan signed
  URL. Bearer hanya melindungi daftar D1, bukan objek S3. API tidak memeriksa
  keberadaan objek dan tidak mengubah akses bucket.

### Stream C6

- Hanya menerima `zone_id` opsional. Kirim bearer lewat header menggunakan
  `fetch` dengan pembaca stream; `EventSource` bawaan browser tidak bisa
  menyetel `Authorization`. Jangan taruh token di URL.
- `200 text/event-stream` dengan `Cache-Control: no-store, no-transform`
  dan `X-Accel-Buffering: no`. Event `camera.event_counts.snapshot` membawa
  JSON yang sama dengan GET C6 `period=today`, tanpa `meta`. Ganti seluruh
  daftar pada setiap snapshot, termasuk `data: []`.
- Commit terkait, deteksi yang mulai masuk rentang hitung, dan pergantian
  hari WIB memicu hitung ulang. [Writer deteksi](scripts/grant_detection_writer.sql)
  cukup insert dan commit; trigger menangani `NOTIFY`.
- Sebelum `200`, kegagalan berupa JSON; `429` untuk batas 4 stream per
  pengguna per proses dan `503` bila kapasitas proses (32 stream), listener,
  atau snapshot pertama tidak tersedia. Setelah `200`, keepalive dan cek sesi
  dijadwalkan tiap 15 detik; kedaluwarsa token atau cek sesi gagal menutup stream.
  Sambung ulang dengan backoff dan token valid saat EOF atau koneksi putus.
  Tidak ada event penutup, replay, atau `Last-Event-ID`.

### Periode analitik

C6, O1–O3, dan V1–V3 memakai kalender WIB dan batas akhir eksklusif.
Periode yang belum berakhir dipotong pada waktu request. `custom` memerlukan
`start_date` dan `end_date` (`YYYY-MM-DD`), maksimum 90 tanggal inklusif;
awal di masa depan ditolak. `live` memakai rentang `today` pada C6 dan O1–O3,
tetapi tidak tersedia pada V1–V3.

O3 dan V2 menerima `15m`, `hour`, atau `day`. Default `hour` untuk `today`,
`yesterday`, dan `custom` hingga dua tanggal; lainnya `day`, kecuali O3
`live` memakai `15m`. Perbandingan `today` memakai kemarin hingga jam yang
sama. Periode 7/30 hari digeser 7/30 hari; bulan berjalan tidak memiliki
pembanding jika bulan sebelumnya terlalu pendek. Tren `null` jika pembanding
nol atau tidak tersedia.

O1/O2 mempertahankan offset Jakarta dan pecahan detik pada cutoff dan
puncak bila ada. O3, V2, dan P1–P3 memakai UTC jika offset historis Jakarta
mengandung detik, tanpa menggeser instan.

### Okupansi

- O1/O2 `current_count` selalu menghitung sejak tengah malam WIB **hari ini**:
  jumlahkan `max(IN − OUT, 0)` per zona aktif. Periode terpilih menentukan
  arus dan puncak, bukan `current_count`. Filter `zone_id` membatasi cakupan
  ke zona aktif, termasuk `meta` O2. O1 `live` tidak punya tren entri terhadap
  periode sebelumnya; tren 15 menit tidak menyeberangi hari WIB.
- Status dari rasio sebelum pembulatan: `safe` di bawah 85%, `warning`
  dari 85% sampai di bawah 90%, `critical` mulai 90%. Tidak ada arus atau
  saldo awal dalam periode berarti `peak: null`; puncak terukur bisa `0`.
- O3 menunjukkan saldo **akhir bucket** atau cutoff jika bucket belum
  selesai. Tepat tengah malam WIB, periode yang mencakup hari ini mendapat
  titik reset nol; periode yang sudah tutup tidak mendapat titik tambahan.

### Pelanggaran

- Hitungan berbasis baris, memakai zona yang tercatat pada deteksi meski
  kamera pindah, offline, atau zona/kamera nonaktif. Rekap per jenis selalu
  memuat `restricted_zone` dan `safety_line`, termasuk hitungan nol.
- **V1:** `rate_per_1000_entries` memakai jumlah baris `IN`; hanya `value`
  yang `null` saat entri nol. `top_zone` dan `top_camera` null bila tidak ada
  pelanggaran. Untuk `top_camera.zone_name`, tampilkan zona saat ini tanpa
  filter atau zona pilihan dengan filter, bukan atribusi ulang kejadian.
- **V2:** bucket kosong berisi nol, tetapi `series: []` bila window belum
  berjalan. `include_entries=true` menambah jumlah `IN`, bukan saldo.
  `last_24h_total` mengabaikan pilihan periode, tetapi tetap memakai
  `zone_id`. Puncak memilih bucket terawal jika seri dan `null` bila kosong;
  `top_zones` menampilkan maksimal tiga. Grid bucket tetap UTC+07:00.
  Jadwal shift menandai `shift_night` berdasarkan awal bucket `15m`/`hour`
  (`[mulai, selesai)`), termasuk bucket kosong dan historis. Selain itu
  `shift: null`, bukan penanda shift siang.
- **V3:** `group_by` wajib: `type`, `zone`, atau `camera`. Persentase memakai
  total yang difilter; grup zona/kamera tanpa pelanggaran tidak dikirim.

### Prediksi

- `date` memakai `YYYY-MM-DD`, default hari ini WIB; tanggal mendatang
  ditolak. P1/P2 menerima `zone_id` untuk zona aktif; P3 selalu mencakup
  semua zona aktif.
- Forecast dihitung saat dibaca dari histori sebelum tanggal target; data
  terlambat bisa merevisi hasil lampau. P1 mengambil puncak dari jumlah
  semua zona pada jam yang sama, bukan jumlah puncak per zona.
- Jika cakupan kosong atau tidak lengkap, puncak total P1 dan prediksi/pita
  P2 bernilai `null`. Periksa `zones_over_threshold.forecasted_zones` untuk
  cakupan sampel. P3 tetap memuat semua zona aktif; tanpa forecast, puncak,
  utilisasi prediksi, dan statusnya `null`, bukan `safe`.
- **P2** hanya menerima `granularity=hour`, bukan `30m`; `actual` adalah
  saldo tepat sebelum **awal jam** dan `null` untuk jam mendatang.
  `now` berisi aktual hingga cutoff request untuk hari ini, atau `null`
  untuk tanggal lampau. **P3** untuk tanggal lampau memakai saldo tepat
  sebelum tengah malam berikutnya. Deteksi tepat pada cutoff tidak ikut.

## Menambah fitur

Gunakan [router zona](app/routes/zones.py) sebagai pola untuk registrasi
`/api/v1`, skema request, dan dependency `CurrentUser`/`AdminUser`.
Ekspor model dari `app/models/__init__.py` dan tambahkan migrasi bila skema
database berubah.
