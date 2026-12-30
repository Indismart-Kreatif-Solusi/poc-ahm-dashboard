# Audit Integrasi Frontend ↔ Backend

Diperbarui: 15 Desember 2026 (pasca-merge PR #82, perubahan frontend menyusul)
Branch: `develop` (PR #82 sudah merge)
Konteks: saat audit ditulis, API masih **dummy** (data uji di schema terpisah), jadi ukuran "berhasil" bukan "field-nya terisi", melainkan **frontend membaca apa yang dikirim backend dan tidak mengarang nilainya sendiri**.

> Pembaruan 15 Des 2026: C5 & D2 sudah dibatalkan mentor dan solusi penggantinya sudah dipasang di frontend (Live View jadi slot kosong, dialog snapshot memakai item D1). `GET /app-shell` dihapus dari frontend (identitas app jadi konstanta lokal, jam header ikut jam browser), `todayWib()` sudah memakai tanggal nyata. Ringkasan di bagian 1 dan 2.2 sudah disesuaikan.

---

## 1. Ringkasan

| Kategori | Jumlah | Arti |
| :--- | :--- | :--- |
| Endpoint **terintegrasi** (ada di backend, dipanggil API asli) | **15** | benar-benar tersambung |
| Endpoint **masih mock** (belum ada di backend) | **2** | frontend memakai data palsu (`/map`, `/detections`) |
| Endpoint **dibatalkan** mentor (C5, D2) | **2** | tidak akan dibuat backend, sudah diganti solusinya |
| Field kontrak **diabaikan** frontend | **1** (sudah diperbaiki) | penyebab data benar tapi tampilan salah |
| Endpoint backend **belum dipakai** frontend | **1** (SSE `event-counts/stream`) | fitur backend menganggur, opsional |
| File mock **mati** (tidak ada pemakai) | **0** | `reports.json` & `notifications.json` sudah dihapus |
| Bug integrasi | **0** | `todayWib()` sudah memakai tanggal nyata |

Angka penting: dari 20 endpoint yang dipanggil frontend, **15 sudah nyata**, **2 masih palsu** (`/map`, `/detections`), dan **3 sudah tidak dipanggil lagi**: C5 & D2 dibatalkan mentor, `/app-shell` dihapus dari kontrak. Tidak ada endpoint terintegrasi yang memakai mock secara diam-diam.

---

## 2. Status per endpoint

### 2.1 Sudah terintegrasi (15)

| Endpoint | Halaman / komponen | Ada di `develop`? |
| :--- | :--- | :--- |
| `POST /auth/login` | Login | ya |
| `GET /auth/me` | Sidebar, Pengaturan | ya |
| `POST /auth/logout` | Logout | ya |
| `GET /zones` (+ CRUD) | Pengaturan, filter zona | ya |
| `GET /cameras` (+ CRUD) | Live View, Pengaturan | ya |
| `GET /cameras/event-counts` | Log kustom di Okupansi | ya |
| `GET /occupancy/summary` | KPI Dashboard, Okupansi | ya |
| `GET /occupancy/zones` | Donut & tabel zona | ya |
| `GET /occupancy/timeseries` | Grafik okupansi | ya |
| `GET /violations/summary` | KPI Pelanggaran, badge sidebar | **belum** (`feat/occupancy-forecast`) |
| `GET /violations/timeseries` | Grafik pelanggaran | **belum** (idem) |
| `GET /violations/breakdown` | Donut jenis/zona/kamera | **belum** (idem) |
| `GET /predictions/summary` | KPI Prediksi, Dashboard | **belum** (idem) |
| `GET /predictions/timeseries` | Grafik prediksi vs aktual | **belum** (idem) |
| `GET /predictions/zones` | Tabel prediksi per zona | **belum** (idem) |

Enam endpoint terakhir sudah terintegrasi di kode. Diperbarui 14 Des: `feat/occupancy-forecast` (#77) dan PR frontend ini (#82) sudah merge ke `develop`, jadi semuanya kini tersedia di branch utama.

### 2.2 Masih mock (2) + 3 tidak dipakai lagi

Diperbarui 14 Des: mentor memutuskan **C5 `GET /cameras/{id}/stream` dan D2 `GET /detections/{id}` tidak jadi dibuat**. Diperbarui 15 Des: solusi penggantinya sudah dipasang.

| Endpoint | Halaman yang kena | Data palsu yang terlihat | Status |
| :--- | :--- | :--- | :--- |
| `GET /map` | Peta Area + kartu "Peta Area — Kepadatan" di Dashboard | angka okupansi zona, koordinat poligon, denah | masih mock |
| `GET /detections` | Riwayat Deteksi, Snapshot Pelanggaran, Live View, Pelanggaran terbaru | `SZ-48213`, `CAM-02`, jam `16:35:02`, thumbnail | masih mock |
| ~~`GET /detections/{id}`~~ (D2) | Dialog "Buka snapshot" | — | **dibatalkan** → dialog memakai item D1 yang diklik |
| ~~`GET /cameras/{id}/stream`~~ (C5) | Live View | — | **dibatalkan** → tile jadi slot kosong |
| ~~`GET /app-shell`~~ | Header & sidebar | — | **dihapus dari kontrak** → `APP_SHELL` konstanta lokal + jam browser |

**Kedua endpoint sisanya (`/map`, `/detections`) belum punya kode di backend mana pun** (daftar route `develop`: `auth`, `cameras`, `occupancy`, `predictions`, `violations`, `zones` — tidak ada `detections` atau `map`). Jadi ini bukan pekerjaan integrasi frontend, tapi backend harus membuatnya dulu.

Konsekuensi pembatalan C5 dan D2 di frontend:

- **D2** hanya dipakai `snapshot-dialog.tsx`. Dialog sekarang menerima item D1 yang diklik; `bounding_boxes` dan `confidence` tidak ditampilkan (hanya ada di response D2).
- **C5** dipakai `camera-feed.tsx` (Live View). Tanpa C5, browser tidak punya URL yang bisa diputar (`stream_url` dari C1 berbentuk `rtsp://`). Keputusan akhir: tiap tile jadi **slot kosong** (kotak putus-putus + nama kamera), tanpa snapshot dan tanpa label LIVE. `hls.js`, `use-camera-stream.ts`, `hls-player.tsx`, dan `mockCameraStream` sudah dihapus.
- **`/app-shell`**: `use-app-shell.ts`, `app-shell-service.ts`, `mocks/app-shell.json` dihapus; identitas app (`APP_SHELL`) jadi konstanta di `features/app-shell/constants.ts`, jam header ikut jam browser (`useNow`).

Yang **sudah siap** di sisi frontend: mapper DTO → view model. Contoh `area-map-service.ts` sudah meratakan `shape.points`, `thresholds`, dan `zone_id` kamera. Begitu `/map` dan `/detections` jadi dengan kontrak yang sama, cukup tambahkan path-nya ke `INTEGRATED_PATH_PATTERNS`.

---

## 3. Field kontrak yang diabaikan frontend

### 3.1 `zones_over_threshold.forecasted_zones` (sudah diperbaiki)

Ini kasus yang sama polanya dengan `series[].shift`: backend mengirim field, frontend tidak membacanya.

```python
# backend/app/services/predictions.py
"zones_over_threshold": {
    "threshold_pct": CRITICAL_PCT,
    "count": len(critical),
    "total_zones": len(scope),
    "forecasted_zones": len(forecast.by_zone),   # <- tidak ada di tipe FE
    "zones": critical,
},
```

Akibatnya, saat `predicted_peak` bernilai `null` (karena ada zona tanpa riwayat), kartu hanya berkata "Belum ada prediksi puncak untuk periode ini" — tanpa menjelaskan bahwa penyebabnya zona yang belum punya riwayat. Pengguna melihat tabel zona berisi prediksi, tapi kartu puncaknya kosong. Membingungkan.

**Perbaikan:**

| File | Perubahan |
| :--- | :--- |
| `features/prediction/types.ts` | tambah `forecasted_zones: number` + dokumentasi relasinya dengan `predicted_peak` |
| `features/prediction/components/prediction-kpi-grid.tsx` | bila `forecasted_zones < total_zones`, pesan jadi "Belum ada prediksi puncak — baru N dari M zona punya riwayat." |
| `mocks/predictions-summary.json` | tambah `"forecasted_zones": 5` agar mock dan API memakai bentuk yang sama |

Sekarang temuan **7.1** di laporan uji tidak lagi jadi teka-teki bagi pengguna: kondisinya dijelaskan langsung oleh data backend.

### 3.2 Field yang sudah dicek dan **cocok**

Tidak ditemukan mismatch lain. Yang diperiksa dan aman:

- **Pelanggaran** — `total`, `by_type`, `change_pct_vs_previous`, `previous_label`, `top_zone`, `top_camera`, `rate_per_1000_entries`, `series[].entries`, `summary.peak`, `summary.top_zones`. Semua field backend dipakai.
- **Okupansi** — `highest_zone`, `cameras.online/total`, `share_of_total_pct`, `peak`, `cameras[]` per zona, `meta.as_of/total_current/total_capacity`. Semua dipakai.
- **Kamera** — `status`, `zone_id`, `stream_url`, `position`. Semua dipakai (kecuali `stream_url` yang hanya ditampilkan, tidak diputar langsung).
- **Auth** — `refresh_token` disimpan di sesi walau belum dipakai (cadangan untuk alur refresh).
- **Deteksi** — `meta.total_pages` dan `meta.per_page` dipakai untuk pagination; `meta` tidak dibuang.

---

## 4. Endpoint backend yang belum dipakai frontend

| Endpoint | Kondisi | Catatan |
| :--- | :--- | :--- |
| `POST /auth/refresh` | ada, tidak dipanggil | sengaja; auto-logout dipilih dulu (lihat laporan uji 7.2d) |
| `GET /cameras/event-counts/stream` | ada (SSE), tidak dipanggil | frontend masih polling tiap 30 detik (`CAMERA_REFETCH_MS`) |

Untuk SSE: polling bukan bug, hanya kurang efisien. Kalau nanti mau, `EventSource` bisa menggantikan polling di `use-camera-event-counts`. Belum dikerjakan karena kontrak event-nya belum dibahas.

---

## 5. Inventaris mock

### 5.1 Masih dipakai (fallback)

Mock tetap hidup karena `NEXT_PUBLIC_INTEGRATED_API=false` mematikannya per path. Ini yang membuat halaman yang belum didukung backend tidak ikut rusak.

| File | Untuk |
| :--- | :--- |
| `map.json` | `/map` |
| `detections.json` + `detections-mock.ts` | `/detections` |
| `cameras.json` + `cameras-mock.ts` | fallback `/cameras` saat mock (bukan streaming lagi — C5 sudah dibatalkan) |
| `zones.json` + `zones-mock.ts` | fallback `/zones` saat mock |
| `login.json` + `login-mock.ts`, `logout-mock.ts`, `auth-me.json` | login saat mock |
| `violations-*.json` (5 file) | fallback Pelanggaran |
| `predictions-*.json` (3 file) | fallback Prediksi |
| `occupancy-*.json` (3 file) + `camera-event-counts.json` | fallback Okupansi |

`app-shell.json` sudah dihapus (bagian 2.2).

### 5.2 File mock mati (0)

`reports.json` dan `notifications.json` sudah dihapus; tidak ada lagi file mock tanpa pemakai.

---

## 6. Bug integrasi yang akan muncul nanti (sudah diperbaiki)

### 6.1 `todayWib()` membekukan tanggal selama `USE_MOCK=true` — selesai

Dulu `lib/clock.ts` memakai `MOCK_NOW = "2026-11-16T16:35:30+07:00"` dan `referenceNow()` yang
bergantung pada `USE_MOCK`, sehingga `todayWib()` selalu mengembalikan 16 Nov 2026 selama mode
mock aktif.

**Perbaikannya (15 Des 2026):** `MOCK_NOW`/`referenceNow()` dihapus dan `todayWib()` selalu memakai
jam sekarang:

```ts
// lib/clock.ts
export function todayWib(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(new Date());
}
```

Data mock `/detections` (`mocks/detections-mock.ts`) ikut di-rebase ke `todayWib()` supaya galeri
snapshot tetap terisi saat `/detections` masih mock. Jam header juga tidak lagi beku: `page-header.tsx`
memakai `useNow()` (jam browser, diselaraskan ke pergantian menit) dan `APP_SHELL` konstanta lokal.

Sisa risiko tinggal satu: begitu `/detections` diintegrasikan, `start_date`/`end_date` sudah benar
(hari ini); tidak ada lagi bug tanggal.

---

## 7. Pesan error yang belum informatif (sudah diperbaiki)

Kartu KPI Dashboard (`features/dashboard/components/kpi-cards.tsx`) menampilkan teks tetap tanpa sebab:

```tsx
function SummaryFallback({ isError }: { isError: boolean }) {
  if (isError) {
    return <p className="text-sm text-status-danger">Gagal memuat ringkasan.</p>;
  }
  ...
}
```

Bandingkan dengan halaman Pelanggaran yang menampilkan "Gagal memuat data: Token kedaluwarsa". Kasus 401 sudah ditangani auto-logout, jadi yang tersisa adalah backend mati, timeout, atau 500 — dan ketiganya masih terlihat sama.

Terbukti saat uji setelah bersih-bersih: dengan `.env.local` menunjuk `develop`, Dashboard menampilkan "Gagal memuat ringkasan." dua kali tanpa petunjuk apa pun, sementara halaman Pelanggaran menampilkan "Gagal memuat data: Not Found".

### 7.1 Bug tambahan: kartu KPI hilang strukturnya saat error

Saat diuji di browser, ternyata masalahnya bukan cuma teks. `SummaryFallback` mengembalikan `<p>` **telanjang**, bukan `<DashboardCard>`. Jadi saat `/violations/summary` gagal, slot kartu ketiga di grid cuma berisi teks merah lepas — tanpa judul, tanpa ikon, tanpa border. Kartu di sebelahnya ("Live People Count") tetap utuh karena ia punya wrapper sendiri.

### 7.2 Perbaikan

| File | Perubahan |
| :--- | :--- |
| `dashboard/components/kpi-cards.tsx` | `SummaryFallback` menerima `title`, `icon`, `error`, `onRetry`; isi error memakai `<CardError>` di dalam `<DashboardCard>` |
| `dashboard/components/live-people-kpi-card.tsx` | teks tetap → `<CardError>` + `refetch` untuk kedua query (summary & timeseries) |
| `occupancy/components/occupancy-composition-card.tsx` | idem untuk donut komposisi |
| `mocks/reports.json`, `mocks/notifications.json` | dihapus — tidak ada pemakai, rutenya hanya placeholder |

`CardError` sendiri tidak diubah: ia sudah dipakai di 11 komponen lain, jadi perbaikan ini menyamakan tiga tempat yang tertinggal.

**Hasil terukur di browser** (kondisi `.env.local` → `develop`, jadi Pelanggaran & Prediksi 404):

| Sebelum | Sesudah |
| :--- | :--- |
| Teks merah melayang di kanan atas, kartu hilang | 3 kartu utuh dengan judul + ikon |
| "Gagal memuat ringkasan." | "Not Found" + tombol "Coba lagi" |
| "Gagal memuat data komposisi." | "Not Found" + tombol "Coba lagi" |
| `strayErrorTexts` = 2 | `strayErrorTexts` = 0 |

E2E 7 halaman tetap 0 console error, 0 exception, 0 HTTP ≥400.

**Sisa yang belum diubah:** kartu grafik "Pelanggaran per Jam" dan "Prediksi Okupansi" masih memakai `<p>` dengan `error.message` (sudah informatif, hanya belum ada tombol "Coba lagi"). Bisa diseragamkan kalau diinginkan.

---

## 8. Kesimpulan

1. **Integrasi 15 endpoint sudah benar.** Tidak ada lagi field kontrak yang diabaikan (setelah `forecasted_zones` dan `shift` diperbaiki).
2. **2 endpoint masih mock (`/map`, `/detections`) karena backend belum punya kodenya.** Bukan utang frontend.
3. **C5, D2, dan `/app-shell` sudah keluar dari kode.** Solusinya: Live View slot kosong, dialog snapshot pakai item D1, identitas app konstanta lokal + jam browser.
4. **`todayWib()` sudah diperbaiki** (bagian 6.1) — tidak ada bug tanggal lagi; data mock `/detections` di-rebase ke hari ini.
5. **Perbaikan kecil yang sudah dikerjakan:** pesan error KPI yang informatif (bagian 7) dan penghapusan 2 file mock mati (`reports.json`, `notifications.json`).
