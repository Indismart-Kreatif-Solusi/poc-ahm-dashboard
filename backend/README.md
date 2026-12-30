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

| Variabel                                                     | Ketentuan                                                                                                                                                                  |
| ------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `JWT_SECRET`                                                 | Wajib untuk API; rahasia acak minimal 32 karakter, misalnya hasil `openssl rand -hex 32`.                                                                                  |
| `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_SECONDS`               | `HS256` (default), `HS384`, atau `HS512`; umur access token berupa detik positif (default `3600`), dibatasi sisa umur sesi.                                                |
| `FRONTEND_HOST`                                              | Origin yang diizinkan CORS, termasuk skema dan port. Default Compose `http://localhost:3000`; template host `http://localhost:5173`.                                       |
| `ADMIN_USERNAME`, `VIEWER_USERNAME`                          | Wajib untuk seed; maksimal 50 karakter setelah whitespace tepi dibuang, tanpa NUL, dan harus berbeda setelah pelipatan huruf ASCII.                                        |
| `ADMIN_PASSWORD`, `VIEWER_PASSWORD`                          | Wajib untuk seed; tidak boleh kosong, hanya whitespace, lebih dari 200 karakter, atau berakhir dengan NUL.                                                                 |
| `DETECTION_MEDIA_BASE_URL`                                   | Wajib saat API startup. Prefix HTTPS publik snapshot dan thumbnail, maksimal 500 karakter, tanpa kredensial, query, atau fragmen. Tidak diperlukan oleh Alembic atau seed. |
| `PREDICTIONS_BAND_PCT`                                       | Pita tampilan P2, bukan interval statistik. Bilangan bulat `0..100`, default `8`.                                                                                          |
| `VIOLATIONS_NIGHT_SHIFT_START`, `VIOLATIONS_NIGHT_SHIFT_END` | Dua jam WIB `HH:MM` yang berbeda, atau kosongkan keduanya untuk menonaktifkan penanda. Jadwal boleh melintasi tengah malam.                                                |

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
| D1                  | `GET /detections`                                                       | `admin`, `viewer`                                                           |
| D3                  | `GET /detections/export`                                                | `admin`, `viewer`                                                           |
| M1                  | `GET /map`                                                              | `admin`, `viewer`                                                           |
| R1                  | `GET /stream/events`                                                    | `admin`, `viewer`                                                           |

`GET /health` di luar `/api/v1` dan tidak memerlukan autentikasi. `200`
berisi `{"status":"ok"}`; `503` berarti probe koneksi database gagal atau
sedang tidak tersedia, bukan hasil pemeriksaan seluruh layanan.

### Peta Area (M1)

`GET /api/v1/map` mengembalikan denah lantai aktif ber-ID terkecil. Gunakan
`?floor=<id>` untuk memilih satu lantai aktif lainnya. `floor` adalah satu-satunya
filter M1. ID tidak valid menghasilkan `400 VALIDATION_ERROR`; lantai tidak
tersedia atau metadata denah belum lengkap menghasilkan `404 NOT_FOUND`.

`data.floor_plan` berisi URL gambar CDN dan ukuran aslinya. Titik
`zones[].shape.points` dan `cameras[].position` relatif terhadap seluruh
gambar (`0..1`, asal kiri atas). Poligon tanpa bidang isian tidak dikirim;
kamera yang punya posisi tetap terlihat walau zonanya tidak punya poligon.
`zone_id`, bukan letak marker, menentukan zona kamera. Kamera dalam pemeliharaan
tetap tampil sebagai `offline`. Denah yang lengkap tanpa objek menghasilkan
`200` dengan dua daftar kosong.

`updated_at` adalah waktu snapshot WIB yang dipakai untuk hitungan okupansi,
bukan waktu gambar diunggah. Status mengikuti O2: `safe` di bawah 85%,
`warning` mulai 85%, `critical` mulai 90%. Daftar zona dan ringkasan halaman
tetap berasal dari O2 dan O1; keduanya tidak otomatis terfilter per lantai.

Seed Basement P1 memakai [denah 1201 × 1101](https://i.ibb.co.com/4nkKCDbK/floorplan-parking-lot.png).
Migrasi data hanya mengganti metadata dan geometri yang masih cocok dengan
seed lama. Bila gambar lantai sudah dikustomisasi, seluruh koordinat lantai
itu dilewati. Simpan nilai lama sebelum upgrade instalasi nyata: downgrade
bukan cara memulihkan koordinat yang telah diedit operator.

**Sebelum merge, push, atau dispatch yang memicu rilis staging/produksi**,
cek `alembic current` pada tiap target. Pastikan revisinya sama dengan head
artefak atau berada di jalur upgrade ke head menurut `alembic history`.
Tahan rilis bila jalurnya tidak dapat diverifikasi. Compose produksi
menjalankan `alembic upgrade head` saat startup tetapi tidak menghentikan
writer lain.

- Jika upgrade melewati `mapseed0001`, siapkan cadangan denah dan koordinat
  yang bisa dipulihkan. Hentikan semua penulisan kamera, termasuk dari
  instance lama dan writer status, dan tunggu transaksi yang masih aktif
  selesai. Tahan rilis bila jeda itu tidak dapat dipastikan.
- Jika `mapseed0001` sudah terpasang, jangan ulangi kalibrasi.
  `c6zone0001` hanya mengubah trigger C6.
- Jika upgrade memasang `live0001`, hentikan writer deteksi dan tunggu
  transaksinya yang masih terbuka selesai sebelum upgrade. Trigger barunya
  membutuhkan lock pada `detections` dengan batas tunggu 5 detik. Tahan
  rilis bila jeda itu tidak dapat dipastikan.
- `violidx0001` menahan penulisan ke `detections` selama index pelanggaran
  dibuat (sekitar 1 detik per 1,5 juta baris); pembacaan tetap berjalan.
- Untuk setiap upgrade yang memasang `c6zone0001`, `live0001`, atau
  `violidx0001`, kegagalan pada batas tunggu lock 5 detik menghentikan startup
  sebelum Uvicorn.
  Compose dapat mencoba ulang otomatis (`restart: unless-stopped`), dan
  probe deploy yang gagal tidak melakukan rollback. Pemilik rilis harus menahan
  promosi dan menghentikan container backend yang gagal untuk menahan
  percobaan ulang, lalu memeriksa log, sumber lock, dan revisi aktual.
  Jangan nyalakan kembali writer yang dijeda saat menyelidiki kegagalan.
- Setelah upgrade, verifikasi revisi, `/health`, M1, dan C6 REST sebelum
  mengaktifkan kembali writer. Verifikasi terputusnya C6b berfilter pada
  fixture terisolasi, bukan dengan mengubah zona nyata. `/docs` yang dapat
  dibuka bukan bukti versi skema, penghentian writer, atau fungsi trigger.

### Sesi dan batas permintaan

- **A2:** kirim `{"refresh_token":"..."}` tanpa bearer. `data` berisi
  `access_token`, `refresh_token` baru, `token_type: "Bearer"`, dan
  `expires_in` (detik). Jangan jalankan refresh paralel; simpan kedua token
  baru sekaligus. Refresh token lama langsung ditolak; mencoba memakainya
  lagi sebelum kedaluwarsa mencabut sesi. Refresh normal tidak mencabut
  access token sebelumnya. Sesi dan refresh token berakhir paling lambat
  8 jam sejak login. Request yang sudah lolos autentikasi tidak dibatalkan.
  JWT refresh yang kedaluwarsa mendapat `401 TOKEN_EXPIRED`; token tidak
  sah atau sesi yang ditolak mendapat `401 UNAUTHORIZED`.
- **A3:** logout mencabut sesi dan mengembalikan `204`. Kirim bearer valid
  dan refresh token yang tercatat untuk sesi yang sama; refresh token boleh
  sudah dirotasi atau kedaluwarsa.
- **A2/A3** dapat mendapat `503 SERVICE_UNAVAILABLE` jika lock sesi sibuk.
  Galat itu bukan tanda sesi dicabut.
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
- **C3:** `is_active` boleh dihilangkan untuk mempertahankan nilai tersimpan;
  jika dikirim, nilainya harus boolean, bukan `null`. Default C2 tetap `true`.
  Pindah zona pada lantai yang sama menjaga posisi marker. Pindah lintas
  lantai menghapus posisi lama sampai dikalibrasi ulang; histori deteksi
  tidak berpindah.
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
  Bila belum ada yang cocok dengan filter hari ini, daftar dan `meta.total`
  memakai hari terakhir yang punya data cocok; lihat `detected_at` sebelum
  menulis "hari ini". Untuk rentang pasti, kirim `start_date` dan `end_date`
  bersama (`YYYY-MM-DD`), maksimal 90 tanggal inklusif. Zona mengikuti event,
  bukan zona kamera saat ini; kamera dan zona nonaktif tetap dapat difilter.
- `q` mencari potongan nama kamera secara literal (abaikan kapitalisasi),
  ID numerik, atau kode `CE-<id>` / `SZ-<id>`. Gunakan `sort=detected_at`
  untuk urutan terlama; default `-detected_at`. ID memecah seri waktu dalam
  arah urutan yang sama.
- Pagination bernomor tetap menjadi default: `page=1`, `per_page=10`
  (maksimal 100). `meta.total` menghitung semua baris yang cocok sebelum
  pagination; halaman di luar hasil tetap mengembalikan total dan daftar
  kosong. Angka itu berlaku per request. Insert/delete di antara request
  dapat menggeser halaman sehingga baris bisa berulang atau terlewat.
- `has_snapshot` memeriksa key snapshot asli, bukan thumbnail. Untuk
  menghitung seluruh pelanggaran hari ini, kirim tanggal hari ini tanpa filter
  ini.
- Untuk navigasi berurutan, mulai dengan `?pagination=cursor&per_page=10`.
  Mode ini mengembalikan `meta.per_page` dan `meta.next_cursor` (token opak
  atau `null` saat habis), tanpa nomor halaman atau total. Untuk melanjutkan,
  kirim `pagination=cursor&cursor=<next_cursor>` dengan filter dan `sort` yang
  sama. `per_page` boleh berubah. Jangan kirim `page` dalam mode ini. Cursor
  yang tidak valid atau tidak cocok dengan query mendapat `400 VALIDATION_ERROR`.
- Cursor mempertahankan rentang WIB serta cutoff eksklusif dari request pertama
  dan melanjutkan dari pasangan `(detected_at, id)` terakhir, meski baris itu
  sudah dihapus. Ini bukan snapshot lintas request: backfill yang belum
  dilewati bisa muncul; perubahan pada baris atau filter bisa memengaruhi hasil.
  Gunakan D3 untuk mengambil seluruh hasil yang konsisten per unduhan.
- Key snapshot atau thumbnail yang tidak ada menghasilkan URL `null`.
  URL yang dikembalikan bersifat publik dan tidak kedaluwarsa, bukan signed
  URL. Bearer hanya melindungi daftar D1, bukan objek S3. API tidak memeriksa
  keberadaan objek dan tidak mengubah akses bucket.

### Ekspor riwayat deteksi (D3)

- `GET /api/v1/detections/export` menerima filter dan sort D1, bukan parameter
  pagination (`page`, `per_page`, `pagination`, `cursor`). Tanpa tanggal, ekspor
  selalu memakai hari ini WIB, meski D1 sedang menampilkan hari sebelumnya;
  rentang eksplisit tetap maksimal 90 tanggal inklusif.
- Unduhan `history-deteksi_<start>_<end>.csv` berisi seluruh hasil filter
  dalam UTF-8 dengan BOM. Hasil kosong tetap memuat header. Sel nama zona
  atau kamera yang berisiko terbaca sebagai formula diberi awalan `Teks: `.
  URL snapshot tetap publik seperti D1, dan sel kosong jika snapshot tidak ada.
- Kirim bearer via header. Aplikasi browser lintas origin yang diizinkan
  dapat membaca `Content-Disposition` untuk nama file. Untuk file besar,
  klien yang ingin tetap hemat memori harus membaca dan menyimpan body
  per potongan; `response.blob()` membaca seluruh body sebelum hasil tersedia.
- Bearer, format parameter, dan rentang tanggal divalidasi sebelum slot
  diambil. Parameter yang gagal validasi ini tetap mendapat `400` saat
  slot penuh. Ekspor valid kedua dalam proses yang sama mendapat `503`;
  keberadaan kamera atau zona baru diperiksa setelah slot tersedia.
- Setelah slot diambil, anggaran persiapan dan transfer adalah 120 detik.
  PostgreSQL membatasi tiap operasi SQL ekspor hingga 15 detik. Batas
  tunggu driver untuk operasi pada koneksi yang sudah terbuka adalah 17
  detik atau sisa anggaran, mana yang lebih pendek. Setiap pengiriman ke
  klien dibatasi 5 detik.
- Timeout saat persiapan menghasilkan `503` JSON sebelum attachment.
  Koneksi baru dari pool, termasuk resolusi hostname, bisa tertahan di
  luar batas tunggu I/O tersebut. Jika koneksi putus atau anggaran habis,
  worker DB yang masih berjalan ditunggu dan cleanup punya anggaran I/O
  driver 2 detik. Karena itu 120 detik bukan jaminan respons selesai atau
  slot langsung bebas; ekspor lain bisa tetap mendapat `503` saat slot
  tertahan. Koneksi yang mengalami timeout I/O dibuang.
- Ulangi unduhan jika body tidak selesai: `200` saja bukan tanda sukses,
  dan unduhan tidak bisa dilanjutkan dari posisi sebelumnya.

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
- Zona filter yang hilang atau nonaktif mengembalikan `404` sebelum `200`.
  Jika perubahan terdeteksi setelah stream dibuka, hanya koneksi dengan
  filter itu yang ditutup. Permintaan ulang dengan zona yang masih tidak
  valid mendapat `404`; pilih zona lain atau hilangkan filter.
- Sebelum `200`, kegagalan berupa JSON; `429` untuk batas 4 stream per
  pengguna per proses dan `503` bila kapasitas proses (32 stream), listener,
  atau snapshot pertama tidak tersedia. Setelah `200`, keepalive dan cek sesi
  dijadwalkan tiap 15 detik; kedaluwarsa token atau cek sesi gagal menutup stream.
  Sambung ulang dengan backoff dan token valid saat EOF atau koneksi putus.
  Tidak ada event penutup, replay, atau `Last-Event-ID`.

### Stream R1

`GET /api/v1/stream/events` mengirim perubahan dashboard tanpa parameter query.
Cara mengirim bearer, header respons, keepalive dan cek sesi tiap 15 detik,
serta EOF tanpa event penutup atau replay sama dengan C6b. `data` tiap event
adalah JSON polos tanpa pembungkus `{success,data}`, berbeda dari C6b.

| Event                   | Isi `data`                                                                                                                    |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `occupancy.updated`     | Seluruh `data` O1 `period=today` tanpa filter zona, ditambah `zones: [{id,current_count,utilization_pct,status}]`             |
| `detection.created`     | Satu item D1 per baris baru, termasuk pelanggaran                                                                             |
| `violation.created`     | Item yang sama, dikirim setelah `detection.created` untuk baris `safe_zone_violation`                                         |
| `camera.status_changed` | `{camera_id,status,changed_at}`; `online` memerlukan `is_active` dan `is_online`, `changed_at` adalah waktu server melihatnya |

- `occupancy.updated` dikirim saat tersambung, saat ada perubahan, saat
  deteksi bertimestamp depan jatuh tempo, dan tiap 20 detik. Perubahan
  kapasitas dan zona baru terbawa oleh hitung ulang 20 detik itu.
- Deteksi yang `detected_at`-nya di depan jam server ditahan sampai jatuh
  tempo. Bila tidak ada klien tersambung saat baris itu disimpan atau semua
  stream ditutup selama menunggu, baris itu baru terlihat pada pengambilan
  REST berikutnya. Baris yang lebih lama dari awal hari ini WIB dan lebih dari
  15 menit lalu tidak diumumkan, tetapi tetap ada di D1.
- Sebelum `200`, kegagalan berupa JSON: `401`, `429` untuk batas 8 stream per
  pengguna per proses, dan `503` bila kapasitas proses (32 stream), listener,
  atau snapshot pertama tidak tersedia. Batas ini terpisah dari C6b.
- Setelah `200`, stream juga ditutup bila klien terlalu lambat membaca,
  listener putus, pembacaan database gagal tiga kali berturut-turut, atau satu
  statement memasukkan terlalu banyak deteksi (sekitar 1000 baris).

Aturan klien:

- Sambungkan stream dulu, baru ambil REST. Setiap tersambung ulang, ambil
  ulang D1, C1, O2, M1, V1–V3, dan O1 bila area difilter. Gunakan backoff dan
  hapus duplikat deteksi berdasarkan `id`. Tampilkan "terputus" bila lebih dari
  30 detik tidak ada byte.
- Hentikan polling O1, M1, D1, dan C1. O3 tetap di-polling; V1–V3 dan prediksi
  tetap diambil lewat REST. O2 tetap di-polling untuk tabel dan donut Okupansi
  per Zona, dan seluruh isi kedua kartu itu diambil dari O2. Kartu lain memakai
  `zones[]`.
- Field ringkasan berlaku untuk semua area. Saat area difilter, pakai `zones[]`
  dan ambil ulang O1 untuk sisanya.
- Ambil ulang O2, M1, dan C1 bila `capacity`, `cameras.total`, atau daftar `id`
  di `zones[]` berubah. Perubahan nama atau tipe zona, serta nama atau zona
  kamera, tidak diumumkan; klien melihatnya saat halaman dibuka lagi atau
  stream tersambung ulang.
- Label "diperbarui" di Denah Parkir memakai `as_of` dari stream, bukan
  `updated_at` M1.
- **Periode:** `entries`, `exits`, dan `peak` hanya untuk kartu berperiode
  `today` atau `live`; pertahankan nilai REST untuk periode lain.
  `entries.change_pct_vs_previous` hanya untuk `today`, karena nilainya `null`
  pada O1 `live`. Field lain tidak bergantung pada periode.
- **Pelanggaran:** saat `violation.created` masuk, ambil ulang V1–V3 dan D1
  yang sedang tampil: kartu Pelanggaran Safe Zone, halaman Pelanggaran, badge
  sidebar (dari V1), Pelanggaran Terbaru, dan Snapshot Pelanggaran. Cukup
  sekali untuk event yang datang bersamaan.
- **History Deteksi:** saat `detection.created` masuk, ambil ulang D1 dengan
  filter dan pencarian aktif, paling sering sekali per 5 detik, hanya jika
  tabel menampilkan halaman 1 dengan urutan terbaru dan rentang yang mencakup
  hari ini. Di halaman lain, jangan ubah baris yang sedang dibaca.

Rilis:

- Upgrade yang memasang `live0001` memerlukan jeda writer deteksi; ikuti
  [daftar periksa rilis](#peta-area-m1). Push ke `staging` atau `main` memicu
  deploy otomatis setelah CI lolos, jadi atur jeda itu sebelum push.
- Keepalive 15 detik berada di bawah default `proxy_read_timeout` nginx
  (60 detik). Pada HTTP/1.1, tiap tab memakai satu dari enam koneksi browser
  per origin.

### Periode analitik

C6, O1–O3, dan V1–V3 memakai kalender WIB dan batas akhir eksklusif.
Periode yang belum berakhir dipotong pada waktu request. `custom` memerlukan
`start_date` dan `end_date` (`YYYY-MM-DD`), maksimum 90 tanggal inklusif;
awal di masa depan ditolak. `live` memakai rentang `today` pada C6 dan O1–O3,
tetapi tidak tersedia pada V1–V3.

O3 dan V2 menerima `15m`, `hour`, atau `day`. Default `hour` untuk `today`,
`yesterday`, dan `custom` hingga dua tanggal; lainnya `day`, kecuali O3
`live` memakai `15m`. Tren entri O1 dan tren pelanggaran V1 membandingkan
rentang yang dipilih dengan rentang sama panjang tepat sebelum awalnya.
Untuk periode berjalan, hanya durasi hingga waktu request yang dibandingkan.
Khusus `today`, pembandingnya adalah kemarin dari tengah malam WIB hingga jam
yang sama. Tren `null` jika hitungan pembanding nol atau pembanding tidak tersedia.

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
  `last_24h_total` selalu bergulir hingga waktu request (eksklusif), terlepas
  dari periode pilihan, tetapi tetap memakai `zone_id`. Puncak memilih bucket
  terawal jika seri dan `null` bila tidak ada pelanggaran; `top_zones`
  menampilkan maksimal tiga. Grid bucket tetap UTC+07:00.
  Jadwal shift menandai `shift_night` berdasarkan awal bucket `15m`/`hour`
  (`[mulai, selesai)`), termasuk bucket kosong dan historis. Selain itu
  `shift: null`, bukan penanda shift siang.
  Mode internal `GET /api/v1/violations/timeseries?period=last_24_full_hours`
  mengembalikan tepat 24 bucket jam utuh terakhir: dari awal jam WIB sehari
  sebelumnya (inklusif) hingga awal jam request (eksklusif). Misalnya pada
  16.35 WIB, grafik memuat kemarin 16.00 sampai hari ini 15.00; jam 16.00
  hari ini belum masuk. `period_total`, `peak`, dan `top_zones` mengikuti
  rentang grafik, bukan rentang bergulir `last_24h_total`.
  Untuk mode ini, gunakan `granularity=hour` atau hilangkan parameter itu;
  granularitas lain dan `start_date`/`end_date` ditolak (`400 VALIDATION_ERROR`).
  Default `today` dan perilaku periode lain tetap sama.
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
