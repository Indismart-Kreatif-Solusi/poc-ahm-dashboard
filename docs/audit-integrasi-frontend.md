# Audit Integrasi Frontend ↔ Backend

Diperbarui: 10 Desember 2026
Branch: `temp/api-integration-pending`
Konteks: API masih **dummy** (data uji di schema terpisah), jadi ukuran "berhasil" bukan "field-nya terisi", melainkan **frontend membaca apa yang dikirim backend dan tidak mengarang nilainya sendiri**.

---

## 1. Ringkasan

| Kategori | Jumlah | Arti |
| :--- | :--- | :--- |
| Endpoint **terintegrasi** (ada di backend, dipanggil API asli) | **15** | benar-benar tersambung |
| Endpoint **masih mock** (belum ada di backend mana pun) | **5** | frontend memakai data palsu |
| Field kontrak **diabaikan** frontend | **1** (sudah diperbaiki) | penyebab data benar tapi tampilan salah |
| Endpoint backend **belum dipakai** frontend | **2** | fitur backend menganggur |
| File mock **mati** (tidak ada pemakai) | **2** | sisa yang bisa dihapus |
| Bug integrasi **tertunda** (muncul saat endpoint jadi) | **1** | belum terasa sekarang |

Angka penting: dari 20 endpoint yang dipanggil frontend, **15 sudah nyata** dan **5 masih palsu**. Tidak ada endpoint terintegrasi yang memakai mock secara diam-diam.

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

Enam endpoint terakhir sudah terintegrasi di kode, tapi **baru ada di branch `feat/occupancy-forecast`**. Di `develop` ia 404 — itu sebabnya PR frontend ini tidak boleh merge lebih dulu.

### 2.2 Masih mock (5)

| Endpoint | Halaman yang kena | Data palsu yang terlihat |
| :--- | :--- | :--- |
| `GET /map` | Peta Area + kartu "Peta Area — Kepadatan" di Dashboard | angka okupansi zona, koordinat poligon, denah |
| `GET /detections` | Riwayat Deteksi, Snapshot Pelanggaran, Live View | `SZ-48213`, `CAM-02`, jam `16:35:02`, thumbnail |
| `GET /detections/{id}` | Dialog "Buka snapshot" | detail deteksi |
| `GET /app-shell` | Header semua halaman | "Senin, 16 Nov 2026 · 16:35 WIB" |
| `GET /cameras/{id}/stream` | Live View | URL HLS contoh |

**Kelima endpoint ini belum punya kode di backend mana pun**, termasuk di `feat/occupancy-forecast` (daftar route: `auth`, `cameras`, `occupancy`, `predictions`, `violations`, `zones` — tidak ada `detections`, `map`, atau `app_shell`). Jadi ini bukan pekerjaan integrasi frontend, tapi backend harus membuatnya dulu.

Yang **sudah siap** di sisi frontend: mapper DTO → view model. Contoh `area-map-service.ts` sudah meratakan `shape.points`, `thresholds`, dan `zone_id` kamera. Begitu `/map` jadi dengan kontrak yang sama, cukup tambahkan path-nya ke `INTEGRATED_PATH_PATTERNS`.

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
| `app-shell.json` | `/app-shell` |
| `detections.json` + `detections-mock.ts` | `/detections` |
| `cameras.json` + `cameras-mock.ts` | `/cameras/{id}/stream`, validasi form kamera |
| `zones.json` + `zones-mock.ts` | validasi form zona |
| `login.json` + `login-mock.ts`, `logout-mock.ts`, `auth-me.json` | login saat mock |
| `violations-*.json` (5 file) | fallback Pelanggaran |
| `predictions-*.json` (3 file) | fallback Prediksi |
| `occupancy-*.json` (3 file) + `camera-event-counts.json` | fallback Okupansi |

### 5.2 File mock mati (2)

| File | Kenapa mati |
| :--- | :--- |
| `reports.json` | rute `/reports` hanya halaman placeholder (`app/(app)/[slug]/page.tsx`), tidak ada service yang membacanya |
| `notifications.json` | idem untuk `/notifications` |

Keduanya sisa dari sebelum halaman placeholder dipakai. Aman dihapus, tapi belum saya sentuh karena di luar cakupan audit ini — bilang saja kalau mau dibersihkan.

---

## 6. Bug integrasi yang akan muncul nanti

### 6.1 `todayWib()` membekukan tanggal selama `USE_MOCK=true`

```ts
// lib/clock.ts
const MOCK_NOW = "2026-11-16T16:35:30+07:00";

export function referenceNow(): Date {
  return USE_MOCK ? new Date(MOCK_NOW) : new Date();
}

export function todayWib(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(referenceNow());
}
```

`todayWib()` dipakai untuk `start_date`/`end_date` oleh **dua pemakai**, keduanya konsumen `/detections`:

| Pemakai | Endpoint | Aman sekarang? |
| :--- | :--- | :--- |
| `violation-snapshot-gallery.tsx` | `/detections` | ya, karena mock |
| `recent-violations-card.tsx` (Live View) | `/detections` | ya, karena mock |

**Kenapa belum jadi bug:** `/detections` masih mock, dan data mock-nya juga dibekukan di 16 Nov 2026. Jadi permintaan dan data konsisten.

**Kenapa akan jadi bug:** begitu `/detections` diintegrasikan, frontend akan meminta data tanggal **16 Nov 2026** padahal hari ini Desember. Hasilnya galeri kosong tanpa error — jenis bug yang paling sulit dilacak.

**Rencana perbaikan (belum dikerjakan):** `referenceNow()` tidak boleh lagi bergantung pada `USE_MOCK` global, tapi pada apakah **data yang sedang ditampilkan** berasal dari mock. Cara paling sederhana: hapus `MOCK_NOW` dan selalu pakai jam sekarang, lalu perbaiki data mock deteksi agar relatif terhadap hari ini. Ini sebaiknya dikerjakan bersamaan dengan integrasi `/detections`, bukan sekarang.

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
2. **5 endpoint masih mock karena backend belum punya kodenya.** Bukan utang frontend.
3. **Satu bug tertunda** (`todayWib`) perlu diselesaikan bersamaan dengan integrasi `/detections`.
4. **Perbaikan kecil yang sudah dikerjakan:** pesan error KPI yang informatif (bagian 7) dan penghapusan 2 file mock mati (`reports.json`, `notifications.json`).
