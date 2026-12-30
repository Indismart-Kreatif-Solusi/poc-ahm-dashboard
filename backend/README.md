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
- Untuk setiap upgrade yang memasang `c6zone0001`, kegagalan pada batas
  tunggu lock 5 detik menghentikan startup sebelum Uvicorn. Compose dapat
  mencoba ulang otomatis (`restart: unless-stopped`), dan probe deploy
  yang gagal tidak melakukan rollback. Pemilik rilis harus menahan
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

### Ekspor riwayat deteksi (D3)

- `GET /api/v1/detections/export` menerima filter dan sort D1 tanpa
  `page` atau `per_page`. Tanpa tanggal, ekspor memakai hari ini WIB;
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

- Isi (`current_count`, `occupancy`, `peak`) adalah saldo `IN − OUT` dikurangi
  saldo terendahnya sejak awal jam yang sama kemarin; pada 10.35, sejak kemarin
  10.00. Saat paling sepi itu dianggap kosong, sehingga orang yang masih di
  dalam pada 00:00 WIB tetap terhitung dan kesalahan kamera tidak menumpuk.
  Kejadian pada waktu yang sama persis dihitung sekaligus.
- Tiap zona memakai titik tersepinya sendiri; semua area memakai titik tersepi
  gabungan zona aktif, karena orang bisa masuk di satu gerbang dan keluar di
  gerbang lain. Karena itu jumlah baris O2 bisa lebih besar dari
  `meta.total_current`; `share_of_total_pct` dibagi jumlah baris.
- Isi bisa berbeda dari `entries − exits` hari ini bila ada orang dari kemarin.
  Batasnya: area yang tidak pernah kosong selama 24 jam terhitung kurang
  sebanyak jumlah orang tersedikitnya; orang yang terlewat saat keluar masih
  terhitung sampai 25 jam; zona yang tidak pernah mencatat `OUT` menampilkan
  semua orang yang masuk selama 24 jam terakhir.
- Periode terpilih menentukan arus dan puncak, bukan `current_count`. Filter
  `zone_id` membatasi cakupan ke zona aktif, termasuk `meta` O2. O1 `live`
  tidak punya tren entri terhadap periode sebelumnya.
- Status dari rasio sebelum pembulatan: `safe` di bawah 85%, `warning`
  dari 85% sampai di bawah 90%, `critical` mulai 90%. `peak: null` berarti
  tidak ada kejadian dalam periode dan isi awalnya 0; puncak terukur bisa `0`.
- O3 menunjukkan isi pada **akhir bucket** atau cutoff jika bucket belum
  selesai. Tepat tengah malam WIB, periode yang mencakup hari ini mendapat
  titik berisi isi saat itu; periode yang sudah tutup tidak mendapat titik
  tambahan.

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
  terlambat bisa merevisi hasil lampau. Hari contoh tiap zona adalah empat hari
  yang sama pada pekan-pekan sebelumnya, atau hari-hari dalam 7 hari terakhir
  bila arus pertama zona tercatat kurang dari 28 hari sebelumnya. Hari tanpa
  arus tetap dihitung dengan isi apa adanya, biasanya 0; hari sebelum arus
  pertama zona diabaikan.
- P2 semua area menjumlahkan rata-rata `IN − OUT` tiap zona sejak 00:00,
  ditambah rata-rata orang yang sudah ada sebelum hari itu dimulai, dengan
  batas 0 hanya pada totalnya. Rata-rata terakhir hanya mencakup hari sejak
  semua zona itu mulai mencatat.
- Zona yang belum pernah mencatat sebelum tanggal target tidak mengosongkan
  prediksi total. Puncak total P1 dan prediksi/pita P2 bernilai `null` hanya
  bila tidak ada zona dalam cakupan yang pernah mencatat sebelum tanggal
  target. Periksa `zones_over_threshold.forecasted_zones` untuk cakupannya. P3
  tetap memuat semua zona aktif; tanpa forecast, puncak, utilisasi prediksi,
  dan statusnya `null`, bukan `safe`. Zona yang lama sepi diprediksi 0 dengan
  status `safe`. Kamera yang mati juga terbaca sebagai zona kosong. Setelah
  mati empat pekan atau lebih, prediksi zona mulai dari 0 dan baru pulih penuh
  setelah empat pekan.
- Puncak P1 dan P3 dihitung per 15 menit: isi tertinggi tiap 15 menit pada
  hari contoh dirata-ratakan, lalu diambil yang tertinggi, atau yang paling awal
  jika seri. `at` adalah awal 15 menit itu. Karena itu puncak P1 bisa lebih
  tinggi dari semua titik P2. Selama ada zona yang arus pertamanya tercatat
  kurang dari 28 hari sebelumnya, puncak semua area di P1 adalah perkiraan:
  tidak pernah di bawah titik P2, tetapi lonjakan singkat di zona lama bisa
  tidak ikut. Puncak tiap zona di P3 tidak terpengaruh.
- **P2** hanya menerima `granularity=hour`, bukan `30m`. Tiap titik adalah isi
  pada **akhir jam**; untuk jam berjalan, `actual` adalah isi saat request.
  `actual` sama dengan `occupancy` O3 per jam dan `null` untuk jam yang belum
  mulai. `now` berisi aktual hingga cutoff request untuk hari ini, atau `null`
  untuk tanggal lampau. **P3** untuk tanggal lampau memakai isi tepat
  sebelum tengah malam berikutnya. Deteksi tepat pada cutoff tidak ikut.

## Menambah fitur

Gunakan [router zona](app/routes/zones.py) sebagai pola untuk registrasi
`/api/v1`, skema request, dan dependency `CurrentUser`/`AdminUser`.
Ekspor model dari `app/models/__init__.py` dan tambahkan migrasi bila skema
database berubah.
