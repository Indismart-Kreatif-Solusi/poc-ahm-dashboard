# Laporan Uji API Backend & Integrasi Frontend

> **Tanggal uji:** 7 Desember 2026
> **Branch:** `develop` (`3d1ae4c`)
> **Lingkungan:** lokal — PostgreSQL 17.6 (native, port 5432), backend FastAPI (uv, Python 3.13), frontend Next.js 16.4.6 (dev server, port 3000)
> **Tujuan:** memastikan endpoint backend benar-benar jalan sebelum disambungkan ke frontend, lalu mengintegrasikan endpoint yang sudah siap tanpa mematikan mock di seluruh aplikasi.

> **Catatan 29 Desember 2026:** laporan ini arsip uji 7 Des, jadi status di dalamnya dibiarkan apa adanya. Sejak itu semua PR backend sudah di-merge ke `develop` (`90eb98b`) dan sisa integrasi selesai: `/map`, `/detections`, dan `/detections/export` kini dipakai frontend, `todayWib()` memakai tanggal nyata, dan `/app-shell` dihapus dari kontrak. Kondisi terkini: **18 endpoint nyata, 0 mock** — lihat [`audit-integrasi-frontend.md`](./audit-integrasi-frontend.md).

---

## 1. Ringkasan

| Aspek | Hasil |
| :--- | :--- |
| Endpoint di backend | **18 path** (17 endpoint + `/health`) |
| Endpoint diuji manual | **18** — semua merespons sesuai kontrak |
| Endpoint dipakai frontend tapi belum ada di backend | **11 path** |
| Integrasi frontend | **13 endpoint** sudah memakai API asli, sisanya tetap mock |
| Uji E2E browser (login → 9 halaman) | **48 request API, 0 gagal, 0 exception, 0 halaman error** |
| `tsc --noEmit` / `eslint` / `next build` | bersih |

Kesimpulan: backend untuk **auth, zona, kamera, okupansi, dan realtime jumlah event kamera** sudah layak dipakai frontend. Halaman yang bergantung pada endpoint yang belum ada (`/detections`, `/violations/*`, `/predictions/*`, `/map`, `/app-shell`) masih memakai mock dan tidak ikut rusak.

---

## 2. Daftar endpoint yang sudah ada

Diambil dari `GET /openapi.json` pada backend yang berjalan.

| # | Method | Path | Status uji |
| :-: | :--- | :--- | :--- |
| 1 | GET | `/health` | OK |
| 2 | POST | `/api/v1/auth/login` | OK |
| 3 | POST | `/api/v1/auth/refresh` | OK |
| 4 | POST | `/api/v1/auth/logout` | OK |
| 5 | GET | `/api/v1/auth/me` | OK |
| 6 | GET | `/api/v1/zones` | OK |
| 7 | POST | `/api/v1/zones` | OK |
| 8 | PUT | `/api/v1/zones/{zone_id}` | OK |
| 9 | DELETE | `/api/v1/zones/{zone_id}` | OK |
| 10 | GET | `/api/v1/cameras` | OK |
| 11 | POST | `/api/v1/cameras` | OK |
| 12 | PUT | `/api/v1/cameras/{camera_id}` | OK |
| 13 | DELETE | `/api/v1/cameras/{camera_id}` | OK |
| 14 | GET | `/api/v1/cameras/event-counts` | OK |
| 15 | GET | `/api/v1/cameras/event-counts/stream` | OK (SSE) |
| 16 | GET | `/api/v1/occupancy/summary` | OK |
| 17 | GET | `/api/v1/occupancy/zones` | OK |
| 18 | GET | `/api/v1/occupancy/timeseries` | OK |

Prefix API adalah `/api/v1`, kecuali `/health` yang berada di root.

---

## 3. Hasil uji per endpoint

### 3.1 Auth (A1–A4)

| Skenario | Harapan | Hasil |
| :--- | :--- | :--- |
| `POST /auth/login` kredensial benar (admin) | 200 + `access_token`, `refresh_token`, `user` | 200, sesuai |
| `POST /auth/login` password salah | 401 `INVALID_CREDENTIALS` | 401 |
| `POST /auth/refresh` dengan refresh token | 200, token baru | 200, `expires_in: 3600` |
| `POST /auth/logout` | 204 | 204 |
| Pakai access token setelah logout | 401 `Sesi tidak berlaku` | 401 |
| `GET /auth/me` | 200 + identitas lengkap | 200 (`initials`, `role_label`, `position`, `shift`, `last_login_at` ada) |

Catatan: `GET /auth/me` mengembalikan bentuk yang sama dengan `user` pada response login, jadi frontend bisa memakai satu tipe (`AuthMe`) untuk keduanya.

### 3.2 Zona (Z1–Z4)

| Skenario | Harapan | Hasil |
| :--- | :--- | :--- |
| `GET /zones` | 5 zona + `meta.total_capacity` | 5 zona, total kapasitas 1800 |
| `GET /zones` tanpa Bearer | 401 `Bearer token wajib dikirim` | 401 |
| `POST /zones` (admin) | 201 + zona baru | 201, `id: 6` |
| `POST /zones` nama duplikat | 409 `Nama zona sudah dipakai` | 409 |
| `POST /zones` `capacity: 0` | 400 validasi | 400, `capacity` ≥ 1 |
| `POST /zones` sebagai viewer | 403 | 403 `Hanya admin yang boleh melakukan aksi ini` |
| `PUT /zones/{id}` | 200 + data terbaru | 200 |
| `DELETE /zones/{id}` | 204 | 204 |
| `DELETE /zones/1` (masih punya kamera) | 409 | 409 |

### 3.3 Kamera (C1–C4, C6, C6b)

| Skenario | Harapan | Hasil |
| :--- | :--- | :--- |
| `GET /cameras` | 6 kamera, status online/offline | 6 kamera, 5 online + 1 offline |
| `POST /cameras` | 201, `code` dibuat otomatis | 201, `code: CAM-07`, `status: offline` |
| `POST /cameras` `zone_id` tidak ada | 400 `Zona tidak ditemukan` | 400 |
| `POST /cameras` `stream_url` skema salah (`ftp://`) | 400 validasi | 400 |
| `PUT /cameras/{id}` | 200 | 200 |
| `DELETE /cameras/{id}` | 204 | 204 |
| `GET /cameras/event-counts` | jumlah event per kamera | sesuai data deteksi |
| `GET /cameras/event-counts?zone_id=1` | hanya kamera zona 1 | CAM-02 & CAM-03 |
| `GET /cameras/event-counts/stream` | SSE `text/event-stream` | 200, frame `camera.event_counts.snapshot` |

### 3.4 Okupansi (O1–O3)

| Skenario | Hasil |
| :--- | :--- |
| `GET /occupancy/summary` (data deteksi uji sudah di-insert) | `current_count: 7`, `entries: 8`, `exits: 2`, `peak: 7 @08:20`, `cameras 5/6` |
| `GET /occupancy/zones` | 5 baris; `share_of_total_pct` totalnya 100%; `peak` per zona terisi |
| `GET /occupancy/timeseries?granularity=15m` | 42 bucket |
| `GET /occupancy/timeseries?granularity=hour` | 11 bucket |
| `GET /occupancy/timeseries?granularity=day` | 1 bucket |
| `period=live`, `today`, `last_7_days`, `last_30_days`, `this_month` | semua 200 |
| `period=yesterday`, `last_month` (belum ada data) | 200, `entries: 0`, `peak: null` |
| `zone_id=999` | 404 `Zona tidak ditemukan` |
| `period=custom` tanpa `start_date`/`end_date` | 400 `start_date dan end_date wajib untuk period=custom` |

Angka berubah setelah 15 baris `detections` uji dimasukkan, artinya query agregasi benar-benar membaca data dan bukan nilai statis.

### 3.5 Realtime SSE (C6b)

| Uji | Hasil |
| :--- | :--- |
| Handshake dengan Bearer | 200, `content-type: text/event-stream; charset=utf-8`, `cache-control: no-store`, `x-accel-buffering: no` |
| Frame pertama | `event: camera.event_counts.snapshot` + data 6 kamera |
| Push otomatis saat `detections` di-insert (stream tetap terbuka) | snapshot baru terkirim < 15 detik tanpa polling; `CAM-02` naik 4 → 5 |

**Temuan penting (khusus Windows):** SSE gagal total (`503 Listener stream belum siap`, log `listener connect failed: InterfaceError`) saat backend dijalankan biasa di Windows. Penyebabnya `psycopg` async tidak bisa jalan di `ProactorEventLoop`.

Dari source `uvicorn/loops/asyncio.py`:

```python
def asyncio_loop_factory(use_subprocess: bool = False):
    if sys.platform == "win32" and not use_subprocess:
        return asyncio.ProactorEventLoop
    return asyncio.SelectorEventLoop
```

Artinya tanpa `--reload` (tanpa subprocess) uvicorn memaksa `ProactorEventLoop` di Windows. **Solusi paling sederhana: jalankan dengan `--reload`**, karena `use_subprocess=True` membuat uvicorn memakai `SelectorEventLoop`. Sudah diverifikasi — SSE langsung 200 dengan `--reload`, tanpa mengubah kode apa pun.

```bash
uv run --locked --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8000 \
  --reload --no-access-log --log-level warning --ws none
```

Alternatif lain bila tidak ingin `--reload`: pakai custom loop factory lewat `--loop modul:fungsi` yang mengembalikan `asyncio.SelectorEventLoop()`.

Ini murni masalah lingkungan dev Windows. Di Linux/Docker (deploy `staging`/`main`) `SelectorEventLoop` sudah default, jadi tidak perlu mengubah kode backend.

---

## 4. Endpoint yang belum ada di backend

Dicek terhadap `openapi.json`. Semua path di bawah mengembalikan 404, sehingga halaman terkait tetap memakai mock.

| Path | Dipakai fitur |
| :--- | :--- |
| `/map` | Peta Area (denah + posisi zona/kamera) |
| `/detections`, `/detections/export` | Riwayat Deteksi |
| `/violations/summary`, `/violations/timeseries`, `/violations/breakdown` | Pelanggaran |
| `/predictions/summary`, `/predictions/timeseries`, `/predictions/zones` | Prediksi |
| `/app-shell`, `/navigation/badges` | Judul/subjudul aplikasi, timestamp header, badge menu |
| `/cameras/{id}/stream` | Playback HLS di Live View |

Catatan tambahan: tim backend menyatakan realtime **okupansi, pelanggaran, dan riwayat deteksi** masih on progress. Yang sudah realtime saat ini hanya jumlah event per kamera (C6b).

---

## 5. Perubahan di frontend

Prinsip: **integrasi per endpoint**, bukan `NEXT_PUBLIC_USE_MOCK=false` global. Kalau mock dimatikan menyeluruh, halaman Peta Area, Pelanggaran, Prediksi, Riwayat Deteksi, dan badge menu akan langsung 404.

### 5.1 File yang diubah

| File | Perubahan |
| :--- | :--- |
| `frontend/src/lib/constants.ts` | `API_URL` fallback jadi `http://localhost:8000/api/v1`; tambah `INTEGRATED_API` + `shouldUseRealApi(path)` berisi daftar path yang sudah didukung backend |
| `frontend/src/lib/api/client.ts` | `request()` dan `send()` memakai `shouldUseRealApi(path)` sebagai penentu mock vs API asli |
| `frontend/src/features/occupancy/types.ts` | `change_15m_pct`, `peak`, `entries.change_pct_vs_previous` jadi nullable; komentar `event_count` disesuaikan |
| `frontend/src/features/dashboard/components/trend-text.tsx` | menerima `value: number \| null` (ikon garis datar bila belum ada pembanding) |
| `frontend/src/features/dashboard/components/live-people-kpi-card.tsx` | tampilkan "Belum ada pembanding 15 mnt" dan "Belum ada data puncak hari ini" saat `null` |
| `frontend/src/features/occupancy/components/occupancy-kpi-grid.tsx` | idem untuk kartu "Masuk" |
| `frontend/src/features/occupancy/components/occupancy-zone-table.tsx` | kolom "Puncak periode" menampilkan "Belum ada data" saat `peak: null` |
| `frontend/.env.local` | `NEXT_PUBLIC_API_URL` ditambah `/v1`, tambah `NEXT_PUBLIC_INTEGRATED_API=true` |
| `frontend/.env.example` | file baru: dokumentasi keempat variabel env, `INTEGRATED_API` default `false` |
| `frontend/Dockerfile`, `docker-compose.yml`, `.github/workflows/ci-cd.yml` | default `NEXT_PUBLIC_API_URL` disamakan ke `/api/v1`; build arg `NEXT_PUBLIC_INTEGRATED_API` ditambahkan |

Path yang dianggap terintegrasi:

```
/auth/login, /auth/logout, /auth/me, /auth/refresh
/zones, /zones/{id}
/cameras, /cameras/{id}
/cameras/event-counts
/occupancy/summary, /occupancy/zones, /occupancy/timeseries
```

Path dinamis ditulis eksplisit supaya `/cameras/{id}/stream` (belum ada) tidak ikut memanggil API asli.

### 5.2 Mismatch kontrak yang diperbaiki

| Field | Sebelumnya di FE | Kenyataan backend | Tindakan |
| :--- | :--- | :--- | :--- |
| `OccupancySummary.change_15m_pct` | `number` | `null` bila tidak ada pembanding 15 menit | tipe jadi `number \| null`, UI menampilkan teks netral |
| `OccupancySummary.peak` | objek wajib | `null` bila periode tanpa deteksi | tipe jadi `OccupancyPeak \| null` |
| `entries.change_pct_vs_previous` | `number` | `null` bila periode sebelumnya kosong | tipe + UI disesuaikan |
| `OccupancyZone.peak` | objek wajib | `null` bila zona tanpa deteksi | tipe + tabel disesuaikan |
| `CameraEventCount.event_count` | komentar "null untuk kamera offline" | selalu angka, offline = `0` | komentar diperbaiki, tipe tetap nullable agar aman |

### 5.3 Yang sengaja belum diintegrasikan

- **Refresh token otomatis.** `POST /auth/refresh` sudah jalan di backend, tapi frontend belum punya logika refresh saat 401. Token berumur 1 jam; setelah itu pengguna harus login ulang.
- **SSE di frontend.** C6b sudah terbukti jalan di backend, tapi belum disambungkan. Catatan: `EventSource` tidak bisa mengirim header `Authorization`, jadi nanti harus pakai `fetch` + `ReadableStream` dengan Bearer token.

---

## 6. Bukti uji end-to-end

Skenario: login lewat form sungguhan di browser headless (Chrome DevTools Protocol), lalu buka 9 halaman.

```
setelah login: {"path":"/dashboard","cookie":"ahm_session=1"}

request API: 48
  - 200 POST /api/v1/auth/login
  - 200 GET  /api/v1/auth/me
  - 200 GET  /api/v1/zones
  - 200 GET  /api/v1/occupancy/summary?period=today
  - 200 GET  /api/v1/occupancy/summary?period=live
  - 200 GET  /api/v1/occupancy/zones?period=today
  - 200 GET  /api/v1/occupancy/zones?period=live
  - 200 GET  /api/v1/occupancy/timeseries?period=today&granularity=hour
  - 200 GET  /api/v1/occupancy/timeseries?granularity=15m
  - 200 GET  /api/v1/cameras
  - 200 GET  /api/v1/cameras/event-counts?period=today
  - 200 OPTIONS ... (preflight CORS, semua 200)

request API gagal: 0
exception di browser: 0
halaman dengan penanda error: 0
```

Halaman yang menampilkan data asli (bukan mock):

| Halaman | Bukti teks di layar |
| :--- | :--- |
| Dashboard | "Okupansi Area vs Kapasitas **8** / **1.800** / **0%** Terisi · Tertinggi: Ramp Masuk 2%", "Live People Count **8** · 0% (15 mnt) · Puncak hari ini **8** orang · **10:18**" |
| Okupansi | "Orang di Area (live) **8** dari kapasitas **1.800** · 0% terisi", tabel zona dari O2, Log Deteksi dari C6 |
| Live View | "Kamera (**6** dari 6 kamera · **5** online)" |
| Pengaturan | "Username **admin** · Peran **Admin** · Login terakhir **Senin, 7 Des 2026 · 10:42 WIB**" |

Halaman yang masih 100% mock: Pelanggaran, Prediksi, Peta Area, Riwayat Deteksi (masih "Halaman ini akan segera hadir"), badge menu.

> **29 Des 2026:** tidak ada lagi halaman yang 100% mock. Pelanggaran dan Prediksi sudah memakai API asli (PR backend sudah merge), Peta Area dan Riwayat Deteksi memakai `/map` dan `/detections`.

---

## 7. Keterbatasan yang masih terlihat

1. **Timestamp header masih mock.** Header semua halaman menampilkan "Senin, 16 Nov 2026 · 16:35 WIB" karena berasal dari `/app-shell` yang belum ada. Setelah data asli masuk, tanggal ini terlihat janggal — bisa sementara diganti waktu sekarang, atau menunggu endpoint `/app-shell`.

   > **29 Des 2026:** selesai. `/app-shell` dihapus dari kontrak; identitas app jadi konstanta lokal `APP_SHELL` dan jam header memakai `useNow()` (jam browser).

2. **Jam acuan dibekukan oleh `USE_MOCK`.** `lib/clock.ts` mengembalikan `2026-11-16T16:35` selama `USE_MOCK=true`. Ini tidak merusak endpoint yang sudah terintegrasi (semuanya memakai `period` preset, bukan `start_date`/`end_date`), tapi perlu diingat kalau nanti ada card yang mengirim rentang tanggal eksplisit: nilainya harus diambil dari `referenceNow()` yang sadar mode integrasi, bukan `USE_MOCK`.

   > **29 Des 2026:** `MOCK_NOW`/`referenceNow()` dihapus; `todayWib()` selalu memakai jam sekarang. Kartu yang mengirim `start_date`/`end_date` (galeri Snapshot Pelanggaran) sudah terverifikasi memakai tanggal WIB hari ini.

3. **Angka Pelanggaran di sidebar (19) dan card Dashboard masih mock**, termasuk trend "12% vs kemarin".

   > **29 Des 2026:** sudah memakai API asli setelah PR backend Pelanggaran merge.
4. **Refresh token belum dipakai**, jadi sesi mati total setelah 1 jam (401 → user harus login ulang).
5. **Belum ada realtime di UI.** Data okupansi masih polling 20 detik; C6b SSE baru terbukti di level API.

---

## 8. Cara menjalankan ulang

```bash
# 1. Backend (dari folder backend/)
uv sync --locked --python 3.13
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 \
  --reload --ws none

# 2. Frontend (dari folder frontend/)
npm run dev
```

> `--reload` bukan sekadar kenyamanan: di Windows, tanpa flag itu uvicorn memakai
> `ProactorEventLoop` yang membuat SSE (`/cameras/event-counts/stream`) gagal 503.

`backend/.env` wajib berisi `POSTGRES_*`, `JWT_SECRET` (32+ karakter), `ADMIN_PASSWORD`, `VIEWER_PASSWORD`. File ini sudah masuk `.gitignore`; jangan di-commit dan jangan dibagikan lewat chat.

Dokumentasi interaktif backend: `http://localhost:8000/docs`.

Panduan lengkap setup tanpa Docker (PostgreSQL native, termasuk playground) ada di [`setup-lokal-windows.md`](./setup-lokal-windows.md).

Uji khusus Event Counts Playground — termasuk bug `ProactorEventLoop` yang membuat `POST /api/detections` 503 dan perbaikannya — ada di [`laporan-uji-playground.md`](./laporan-uji-playground.md).
