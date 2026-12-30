# Laporan Uji API Pending — Pelanggaran & Prediksi

> **Tanggal uji:** 10 Desember 2026
> **Branch kerja:** `temp/api-integration-pending` (dari `feature/api-integration` @ `af4b079`)
> **Sumber backend yang diuji:** `feat/occupancy-forecast` @ `2b5d006` — **belum merge ke `develop`**
> **Lingkungan:** lokal Windows — PostgreSQL 17 (native), backend FastAPI (port 8001), frontend Next.js 16.4.6 (port 3000)
> **Tujuan:** memastikan 6 endpoint Pelanggaran & Prediksi yang masih tertahan di PR benar-benar sesuai kontrak, lalu menyambungkannya ke frontend tanpa merusak halaman yang sudah jalan.

> **Catatan 29 Desember 2026:** laporan ini adalah arsip uji 10 Des, jadi angka dan status di dalamnya sengaja dibiarkan apa adanya. Sejak itu PR backend sudah di-merge ke `develop` dan sisa integrasi selesai:
> - `/map` (PR #87), `/detections` (PR #93), dan `/detections/export` (PR #92) **sudah ada di backend dan dipakai frontend** — jadi semua sebutan "masih mock" untuk ketiganya di laporan ini tidak berlaku lagi.
> - `todayWib()` sudah memakai tanggal nyata dan header memakai jam browser (`useNow`), bukan lagi "16 Nov 2026 · 16:35 WIB".
> - `GET /app-shell` dihapus dari kontrak, `GET /cameras/{id}/stream` (C5) dan `GET /detections/{id}` (D2) dibatalkan mentor.
> - Kondisi terkini ada di [`audit-integrasi-frontend.md`](./audit-integrasi-frontend.md): **18 endpoint nyata, 0 mock**.

---

## 1. Ringkasan

| Aspek | Hasil |
| :--- | :--- |
| Endpoint baru yang diuji | **6** — semuanya `200` |
| Endpoint tersebut di `develop` | **404** (belum ada) — sudah dikonfirmasi dengan token `develop` sendiri |
| Mismatch kontrak ditemukan | **9 field** di 2 modul |
| File frontend diubah | **32** (semuanya di `frontend/src`, dihitung terhadap `origin/develop`) |
| `tsc --noEmit` / `eslint` | bersih, 0 error |
| Uji E2E browser (login → 7 halaman) | **0 exception, 0 console error, 0 HTTP error, 0 teks rusak** |
| Endpoint Pelanggaran/Prediksi terpanggil dari UI | semua `200`, angka di layar cocok dengan respons API |
| Temuan UX dari review manual | **5** (badge sidebar, total batang chart, skala sumbu kanan, auto-logout, shift malam hardcode) — semuanya sudah diperbaiki dan diukur ulang |

Kesimpulan: **kontrak Pelanggaran (V1–V3) dan Prediksi (P1–P3) layak disambungkan.** Yang perlu dibereskan bukan backend, melainkan asumsi tipe di frontend — banyak field yang di mock selalu terisi, ternyata boleh `null`.

---

## 2. Kenapa perlu backend terpisah

Endpoint ini belum ada di `develop`. Kalau frontend diarahkan ke backend `develop` (port 8000), keenam path mengembalikan **404**, sehingga halaman Pelanggaran dan Prediksi jatuh ke error, bukan mock.

Karena itu diuji terhadap worktree terpisah di **`..\ahm-backend-pending`** (di luar folder frontend), dijalankan di **port 8001**. Backend `develop` tetap hidup di 8000 dan tidak disentuh. Tidak ada branch milik orang lain yang di-commit, di-push, atau di-merge.

---

## 3. Isolasi data uji

Data uji tidak boleh mengotori data `develop`. Solusinya bukan database baru (user DB tidak punya hak `CREATEDB`), melainkan **schema terpisah** di database yang sama:

```powershell
$env:PGOPTIONS = "-c search_path=ahm_pending"
```

Isi schema dibuat dari dump `public` dengan prefix diganti. Hasil verifikasi: 8/8 tabel identik dengan `public` sebelum data uji dimasukkan.

| Tabel | `public` | `ahm_pending` (sebelum uji) |
| :--- | ---: | ---: |
| `users` | 2 | 2 |
| `zones` | 5 | 5 |
| `cameras` | 6 | 6 |
| `floors` | 1 | 1 |
| `detections` | 20 | 20 |
| `auth_sessions` | 39 | 39 |
| `refresh_tokens` | 40 | 40 |
| `alembic_version` | 1 | 1 |

Untuk menguji agregasi dengan angka yang masuk akal, ke schema itu ditambahkan **12 pelanggaran** (`safe_zone_violation`: 7 `restricted_zone`, 5 `safety_line`) dan **45 arus masuk** (`people_flow` arah `IN`) pada 10 Des 2026 pukul 06:00–10:26 WIB. Setelah itu:

```
public.detections      = 20   (tidak berubah)
ahm_pending.detections = 77
```

Data `develop` tetap utuh sepanjang pengujian.

> Catatan: migration `feat/occupancy-forecast` identik dengan `develop` (9 file, head `c6evt0001`), jadi skema tabel tidak berubah — yang berbeda hanya kode service dan router.

---

## 4. Endpoint yang diuji

| # | Endpoint | Status | Catatan |
| :-: | :--- | :--- | :--- |
| V1 | `GET /violations/summary` | 200 | angka cocok dengan isi tabel |
| V2 | `GET /violations/timeseries` | 200 | `granularity=hour`, 11 bucket hari ini |
| V3a | `GET /violations/breakdown?group_by=type` | 200 | 2 jenis |
| V3b | `GET /violations/breakdown?group_by=zone` | 200 | 5 zona |
| V3c | `GET /violations/breakdown?group_by=camera` | 200 | 6 kamera |
| P1 | `GET /predictions/summary` | 200 | lihat temuan 7.1 |
| P2 | `GET /predictions/timeseries` | 200 | 24 bucket, `band_pct: 8` |
| P3 | `GET /predictions/zones` | 200 | 5 zona |

Contoh respons nyata (V1, setelah data uji masuk):

```json
{
  "total": 12,
  "by_type": [
    { "type": "restricted_zone", "label": "Masuk zona terlarang", "count": 7 },
    { "type": "safety_line", "label": "Lewat batas aman", "count": 5 }
  ],
  "change_pct_vs_previous": null,
  "previous_label": "kemarin",
  "top_zone": { "id": 1, "name": "Area Tengah", "count": 7, "pct": 58.3 },
  "top_camera": { "id": 2, "code": "CAM-02", "zone_name": "Area Tengah", "count": 4 },
  "rate_per_1000_entries": { "value": 266.7, "violations": 12, "entries": 45 }
}
```

`266.7` = `1000 × 12 / 45`, jadi rumusnya benar.

Contoh P3 (perhatikan `predicted_peak` **berbentuk objek**, bukan angka):

```json
{
  "zone": { "id": 1, "name": "Area Tengah", "type": "parking" },
  "capacity": 500,
  "current_count": 0,
  "predicted_peak": { "count": 8, "at": "2026-12-10T14:00:00+07:00" },
  "predicted_utilization_pct": 1.6,
  "status": "safe",
  "status_label": "Aman"
}
```

---

## 5. Mismatch kontrak yang diperbaiki

Semua mismatch di bawah **tidak terlihat saat mode mock** karena mock selalu mengisi field-nya. Baru muncul ketika data asli masuk.

### 5.1 Pelanggaran

| Field | Asumsi FE | Kenyataan backend | Tindakan |
| :--- | :--- | :--- | :--- |
| `summary.change_pct_vs_previous` | `number` | `null` bila periode pembanding kosong | jadi `number \| null`; UI menampilkan "Belum ada pembanding" |
| `summary.top_zone` | objek wajib | `null` bila belum ada pelanggaran | jadi `... \| null`; kartu menampilkan "—" + penjelasan |
| `summary.top_camera` | objek wajib | idem | idem |
| `summary.rate_per_1000_entries.value` | `number` | `null` bila `entries = 0` | jadi `number \| null` |
| `timeseries.summary.peak` | objek wajib | `null` bila semua bucket 0 | jadi `... \| null`; caption menampilkan "—" |
| `timeseries.series[].shift` | `string` | `null` bila jadwal shift malam tidak dikonfigurasi | jadi `"shift_night" \| null` |

### 5.2 Prediksi

| Field | Asumsi FE | Kenyataan backend | Tindakan |
| :--- | :--- | :--- | :--- |
| `summary.predicted_peak` | objek wajib | `null` bila ada zona tanpa riwayat (lihat 7.1) | jadi `... \| null` |
| `summary.predicted_peak.utilization_pct` | wajib | hanya ada bila `predicted_peak` ada | jadi `number \| null` |
| `zones[].predicted_peak` + `zones[].peak_at` | dua field angka/string | satu objek `{ count, at }` atau `null` | tipe DTO baru + fungsi perataan di service |
| `zones[].status` / `status_label` | wajib | `null` bila zona tanpa prediksi | jadi nullable; tabel menampilkan "Belum ada prediksi" |
| `zone.type_label` | dipakai | tidak dikirim P3 (hanya `id`, `name`, `type`) | sudah opsional, tabel tidak memakainya |

Bentuk mock `predictions-zones.json` ikut diubah mengikuti DTO backend (objek bersarang), supaya mode mock dan mode API memakai jalur kode yang sama. Perataan ke bentuk tabel dilakukan sekali di `prediction-service.ts`, bukan di komponen.

---

## 6. Perubahan frontend

| File | Perubahan |
| :--- | :--- |
| `lib/constants.ts` | tambah pattern `/violations/(summary\|timeseries\|breakdown)` dan `/predictions/(summary\|timeseries\|zones)` ke `INTEGRATED_PATH_PATTERNS` |
| `features/violations/types.ts` | 6 field jadi nullable (tabel 5.1) |
| `features/violations/components/violations-kpi-grid.tsx` | guard `null` di 4 KPI |
| `features/violations/components/violations-hourly-chart.tsx` | `peak` boleh `null` |
| `features/dashboard/components/violations-kpi-card.tsx` | guard `change_pct_vs_previous` |
| `features/prediction/types.ts` | `PredictionsSummary` nullable + `PredictionZoneDto` baru |
| `features/prediction/services/prediction-service.ts` | `toPredictionZone()` meratakan `{ count, at }` |
| `features/prediction/components/prediction-kpi-grid.tsx` | KPI puncak aman saat `null` |
| `features/prediction/components/prediction-vs-actual-chart.tsx` | anotasi puncak hanya digambar bila ada |
| `features/prediction/components/occupancy-prediction-card.tsx` | idem, untuk kartu di Dashboard |
| `features/prediction/components/prediction-zone-table.tsx` | status/angka `null` → "—" / "Belum ada prediksi" |
| `mocks/predictions-zones.json` | dibentuk ulang mengikuti DTO backend |

Dari review manual di browser, tiga hal berikut juga dirapikan:

| File | Perubahan |
| :--- | :--- |
| `components/layout/sidebar-content.tsx` | badge menu "Pelanggaran" diambil dari V1 (`useViolationsSummary`), bukan dari `/navigation/badges` yang belum ada — angka sidebar dan kartu KPI kini selalu sama |
| `features/app-shell/services/app-shell-service.ts` | berhenti memanggil `/navigation/badges`; `navBadges` dihapus dari `AppShellData` |
| `features/app-shell/types.ts` | `NavigationBadges` dihapus |
| `mocks/navigation-badges.json` | dihapus (tidak ada pemakai lagi) |
| `features/violations/components/violations-vs-entries-chart.tsx` | bucket 00:00–05:00 tidak lagi dibuang, dan batas atas sumbu kanan jadi adaptif |
| `features/auth/session-end.ts` | modul baru: pengakhir sesi idempoten + listener redirect |
| `features/auth/components/session-guard.tsx` | modul baru: auto-logout saat token kedaluwarsa |
| `lib/api-client.ts` | 401 (selain login/refresh) memicu pengakhiran sesi |
| `app/(app)/layout.tsx` | memasang `SessionGuard` |
| `app/(auth)/login/page.tsx` | notice `?reason=expired` |
| `features/auth/components/login-form.tsx` | menampilkan notice sesi berakhir |
| `features/auth/hooks/use-login.ts` | reset state auto-logout setelah login ulang |
| `features/violations/utils.ts` | konstanta shift malam hardcode dihapus, diganti `isNightShift(bucket)` |
| `features/violations/types.ts` | tipe `shift` diperketat jadi `"shift_night" \| null` |
| `features/violations/components/violations-hourly-chart.tsx` | blok "Shift malam" membaca `bucket.shift` dari backend |
| `features/dashboard/components/kpi-cards.tsx` | fallback error tetap dibungkus `DashboardCard` + `CardError` + `refetch` |
| `features/dashboard/components/live-people-kpi-card.tsx` | error memakai `CardError` + `refetch` kedua query |
| `features/occupancy/components/occupancy-composition-card.tsx` | idem |
| `mocks/reports.json`, `mocks/notifications.json` | dihapus (tidak ada pemakai) |

Tidak ada file backend yang diubah, dan `.env.local` (yang menunjuk ke port 8001 selama pengujian) tetap masuk `.gitignore`.

---

## 7. Temuan

Tiga catatan pertama perlu keputusan bersama tim backend sebelum merge. Lima berikutnya (7.2–7.2d) adalah temuan dari review manual di browser dan sudah diperbaiki di branch ini. Dua sisanya sekadar informasi agar tidak salah dibaca sebagai bug.

### 7.1 Prediksi agregat hilang bila satu zona belum punya riwayat

`predictions.py` memakai `total_profile()`, yang mengembalikan `None` bila **ada satu saja** zona tanpa profil forecast:

```python
for zone in zone_ids:
    profile = forecast.by_zone.get(zone)
    if profile is None:
        return None
```

Akibatnya, karena `Blok Selatan` (zona 4) belum punya riwayat, seluruh agregat ikut mati:

- P1 → `"predicted_peak": null`
- P2 → `"predicted": null` untuk **semua 24 bucket** (garis prediksi dan pita ±8% tidak tergambar)
- P3 → tetap normal, karena dihitung per zona

Di UI hasilnya: kartu "Prediksi Puncak" menampilkan "Belum ada prediksi puncak untuk periode ini", grafik hanya berisi garis aktual, tapi tabel zona tetap menampilkan angka prediksi. Secara teknis konsisten, tapi secara UX membingungkan — pengguna melihat prediksi per zona tapi tidak melihat prediksi total.

Opsi yang bisa dipilih tim backend: (a) abaikan zona tanpa riwayat lalu tandai `forecasted_zones < total_zones` (field ini sudah dikirim), atau (b) biarkan seperti sekarang dan frontend menampilkan keterangan tambahan. **Frontend saat ini aman untuk keduanya.**

**Tambahan (audit integrasi):** `forecasted_zones` sebelumnya tidak dibaca frontend sama sekali — pola yang sama dengan `shift` di 7.2. Sekarang field itu dipakai: bila `forecasted_zones < total_zones`, kartu "Prediksi Puncak" menjelaskan "Belum ada prediksi puncak — baru N dari M zona punya riwayat." Jadi meski backend tetap memilih opsi (b), pengguna tahu kenapa puncaknya kosong. Rinciannya di [`audit-integrasi-frontend.md`](./audit-integrasi-frontend.md) bagian 3.1.

### 7.2 Frontend mengabaikan `shift`, memakai jam hardcode (sudah diperbaiki)

`VIOLATIONS_NIGHT_SHIFT_START` / `VIOLATIONS_NIGHT_SHIFT_END` tidak diisi di `backend/.env`, jadi `violations_night_shift` bernilai `None` dan `series[].shift` **selalu `null`** (diverifikasi: 0 dari 16 bucket pada `granularity=hour`, dan 0 dari 1 pada `granularity=day`).

Tapi blok "Shift malam" di grafik **tetap tergambar**, karena frontend tidak membaca field itu sama sekali. Di `frontend/src/features/violations/utils.ts` jamnya dipatok konstanta:

```ts
const NIGHT_SHIFT_START_HOUR = 22;
const NIGHT_SHIFT_END_HOUR = 5;

export const isNightHour = (iso: string) => {
  const hour = hourOf(iso);
  return hour >= NIGHT_SHIFT_START_HOUR || hour <= NIGHT_SHIFT_END_HOUR;
};
```

Tidak ada satu baris pun di `frontend/src/features/violations/` yang membaca `bucket.shift`. Akibatnya muncul **config drift**: penanda shift dihitung di dua tempat yang tidak saling tahu. Contohnya kalau backend diisi `START=22:00 END=05:00`, backend menandai 22:00–04:59 sementara frontend masih ikut jam 05:00; kalau diisi `START=23:00`, frontend masih ikut jam 22:00. Tidak ada yang error — hanya diam-diam berbeda.

**Perbaikan (dipilih opsi a): frontend membaca kontrak, backend tidak disentuh.**

| File | Perubahan |
| :--- | :--- |
| `features/violations/utils.ts` | konstanta `NIGHT_SHIFT_*` dan `isNightHour()` dihapus, diganti `isNightShift(bucket)` yang membaca `bucket.shift === "shift_night"` |
| `features/violations/types.ts` | tipe `shift` diperketat dari `string \| null` menjadi `"shift_night" \| null` |
| `features/violations/components/violations-hourly-chart.tsx` | `nightRows` memakai `series.filter(isNightShift)` |

`<ReferenceArea>` "Shift malam" **tidak diubah** — begitu backend mengisi `VIOLATIONS_NIGHT_SHIFT_START`/`_END`, blok hijau langsung muncul tanpa perlu mengubah frontend lagi. Itu bukti kontraknya benar-benar tersambung.

**Konsekuensi yang disepakati:** selama API masih dummy (`shift: null` di semua bucket), blok hijau **tidak muncul**. Itu memang data apa adanya — backend menyatakan belum ada jadwal shift, dan frontend tidak lagi mengarang jamnya sendiri.

Verifikasi: `granularity=hour` 16 bucket dengan `shift_non_null = 0`, `granularity=day` 1 bucket `shift_non_null = 0`. Di `/dashboard` label "Shift malam" tidak ada, batang tetap 10 dengan label `2,3,2,3,2` + `2,3,2,3,2`, dan tidak ada pesan error.

### 7.2a Badge sidebar memakai angka mock (sudah diperbaiki)

Sidebar menampilkan **19** dari `/navigation/badges` (mock `navigation-badges.json`), sementara kartu "Total Pelanggaran" di halaman yang sama menampilkan **12** dari V1. Endpoint badge memang belum ada di backend.

Perbaikan: badge kini dihitung dari `useViolationsSummary({ period: "today" })` — query yang sama dengan kartu KPI, jadi angkanya otomatis identik dan tidak ada request tambahan. Pemanggilan `/navigation/badges` beserta mock-nya dihapus. Kalau nanti endpoint badge resmi dibuat (mis. karena ingin juga menampilkan `cameras_offline`), tinggal pindahkan sumbernya kembali.

### 7.2b Total batang chart bisa berbeda dengan KPI (sudah diperbaiki)

`buildRows()` di `violations-vs-entries-chart.tsx` menyaring `hourOf(bucket_start) >= OPEN_HOUR` (06:00). Selama tidak ada pelanggaran dini hari angkanya kebetulan cocok, tapi begitu ada pelanggaran 00:00–05:00, batangnya hilang dari chart dan jumlah batang tidak lagi sama dengan kartu Total Pelanggaran.

Perbaikan: semua bucket pada hari itu digambar; `OPEN_HOUR`/`CLOSE_HOUR` sekarang hanya dipakai untuk padding ujung kanan sumbu X (tetap penuh sampai 22:00). Verifikasi: 10 label batang `2,3,2,3,2` + `2,3,2,3,2` = **12**, sama dengan V1 `total: 12`.

### 7.2c Garis "orang masuk" menempel di dasar (sudah diperbaiki)

Sumbu kanan dipaksa `domain={[0, Math.ceil(dataMax / 200) * 200]}`. Angka 200 masuk akal untuk data produksi, tapi pada data uji (maks 10 orang/jam) sumbu jadi 0–200 sehingga garis entries praktis rata di dasar dan tidak terbaca.

Perbaikan: batas atas dihitung `niceEntriesMax()` — langkah adaptif `[1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10] × 10^n`, minimum 5. Contoh: maks 10 → 10, maks 266 → 300, maks 3.412 → 4.000. Sumbu kanan `/violations` kini `0 / 3 / 6 / 10` dan kurva arus masuk terlihat penuh.

### 7.2d Token kedaluwarsa tidak auto-logout (sudah diperbaiki)

Ini temuan paling mengganggu saat review manual. Setelah login lebih dari satu jam (`ACCESS_TOKEN_EXPIRE_SECONDS=3600`), semua query dijawab `401 TOKEN_EXPIRED` dan setiap kartu menampilkan pesannya sendiri: "Gagal memuat ringkasan.", "Gagal memuat data: Token kedaluwarsa", dan seterusnya. Pengguna tidak pernah diarahkan ke halaman login — halaman dashboard hanya jadi penuh tulisan merah sampai ia menekan logout manual.

Penyebabnya `apiClient` hanya menyisipkan header `Authorization`; tidak ada penanganan 401 sama sekali. Backend sebenarnya sudah menyediakan `POST /auth/refresh`, tapi belum dipakai frontend.

Perbaikan (tanpa menyentuh backend):

| File | Perubahan |
| :--- | :--- |
| `features/auth/session-end.ts` | modul baru: `endSession()` idempoten (hapus token + cookie), `subscribeSessionEnd()`, `resetSessionEndState()` |
| `features/auth/components/session-guard.tsx` | modul baru: timer dari `expiresAt` + cek ulang saat tab kembali aktif, lalu `queryClient.clear()` dan `router.replace("/login?reason=expired")` |
| `lib/api-client.ts` | interceptor response memanggil `endSession()` pada 401, kecuali `/auth/login` dan `/auth/refresh` |
| `app/(app)/layout.tsx` | memasang `<SessionGuard />` di dalam `AppShell` |
| `app/(auth)/login/page.tsx` | membaca `?reason=expired` dan meneruskan notice ke form |
| `features/auth/components/login-form.tsx` | menampilkan notice "Sesi Anda berakhir. Silakan masuk kembali…" |
| `features/auth/hooks/use-login.ts` | `resetSessionEndState()` agar tab yang sama bisa login ulang dan tetap kena auto-logout berikutnya |

Kenapa dua jalur (timer **dan** 401): timer menangkap kasus pengguna diam di satu halaman tanpa request baru, sedangkan 401 menangkap kasus token dicabut di server walau `expiresAt` masih jauh.

Diuji lewat browser (4 skenario):

| Skenario | Hasil |
| :--- | :--- |
| A. `expiresAt` dipersingkat jadi 4 detik | otomatis pindah ke `/login?reason=expired`, token & cookie terhapus, notice tampil |
| B. `accessToken` dirusak (401 dari backend) | idem, tanpa perlu menunggu timer |
| C. Login ulang setelah auto-logout | masuk ke `/dashboard`, `/violations` normal, badge 12, tanpa pesan error |
| C2. Kedaluwarsa kedua di tab yang sama | auto-logout tetap bekerja (membuktikan `resetSessionEndState` benar) |
| D. Password salah | tetap di `/login` dengan pesan "Username atau password salah.", **tidak** memicu auto-logout |

Catatan: frontend masih **belum** memakai `POST /auth/refresh`. Auto-logout ini sengaja dipilih karena lebih sederhana dan pasti benar; kalau nanti ingin sesi panjang tanpa login ulang, refresh token bisa ditambahkan di titik yang sama (`endSession` tinggal diganti alur refresh).

### 7.3 `predicted_utilization_pct` bertipe float

Contoh: `1.6`, bukan `2`. Frontend membulatkan saat menampilkan (`Math.round`), jadi tidak masalah — hanya perlu diketahui kalau ada konsumen lain yang mengharapkan integer.

### 7.4 Donut okupansi 100% di satu zona — artefak data uji

Selama pengujian, donut "Okupansi per Zona" menampilkan `Ramp Masuk 100,0%` dan sisanya `0,0%`. Ini **bukan bug**, melainkan karena 45 baris `people_flow` yang dipakai menguji semuanya saya insert dengan `zone_id = 2` (Ramp Masuk). Dengan data produksi yang tersebar antar zona, komposisinya akan normal.

Hal yang sama berlaku untuk kartu **"Peta Area — Kepadatan"** di Dashboard: angkanya (Area Tengah 92%, Ramp Masuk 87%) masih **mock**, karena `/map` belum ada di backend. Jadi dua kartu yang bersebelahan bisa terlihat tidak sinkron — satu dari API, satu dari mock. Ini akan selesai setelah `/map` tersedia.

> **29 Des 2026:** `/map` sudah tersedia di backend (PR #87) dan sudah dipakai frontend, jadi kartu Peta Area kini memakai angka asli. Ketidaksinkronan antar kartu di atas sudah tidak terjadi.

---

## 8. Bukti uji end-to-end

Skenario: login lewat form sungguhan di Chrome headless (Chrome DevTools Protocol), lalu buka 7 halaman. Semua request API mengarah ke backend pending di port 8001.

```
request API Pelanggaran/Prediksi (semua 200):
  GET /violations/summary?period=today
  GET /violations/timeseries?period=today&granularity=hour
  GET /violations/timeseries?period=today&include_entries=true&granularity=hour
  GET /violations/breakdown?period=today&group_by=type
  GET /violations/breakdown?period=today&group_by=zone
  GET /violations/breakdown?period=today&group_by=camera
  GET /predictions/summary?period=today
  GET /predictions/timeseries?period=today
  GET /predictions/zones?period=today

console error   : 0
exception       : 0
HTTP >= 400     : 0
teks rusak (NaN / undefined / Invalid Date / [object Object]) : 0
```

Angka di layar dibandingkan langsung dengan respons API:

| Halaman | Teks di layar | Nilai API |
| :--- | :--- | :--- |
| Pelanggaran | Total **12** · "Belum ada pembanding" | `total: 12`, `change_pct_vs_previous: null` |
| Pelanggaran | Zona Terbanyak **Area Tengah** · 7 pelanggaran · 58% | `top_zone: {name: "Area Tengah", count: 7, pct: 58.3}` |
| Pelanggaran | Kamera Terbanyak **CAM-02** · Area Tengah · 4 | `top_camera: {code: "CAM-02", count: 4}` |
| Pelanggaran | **266,7** / 1.000 · 12 dari 45 orang masuk | `rate_per_1000_entries: {value: 266.7, ...}` |
| Pelanggaran | Puncak **07:00 (3)** | `peak: {bucket_start: "...T07:00...", count: 3}` |
| Pelanggaran | Per Zona: Area Tengah 7 · 58% | `group_by=zone` item pertama |
| Pelanggaran | Per Kamera: CAM-02 4 · 33% | `group_by=camera` item pertama |
| Prediksi | Prediksi Puncak **—** · "Belum ada prediksi puncak" | `predicted_peak: null` |
| Prediksi | Tabel: Area Tengah 500 / 0 / **8** / **14:00** / 2% / Aman | `{capacity: 500, predicted_peak: {count: 8, at: "...T14:00..."}}` |
| Prediksi | Tabel: Blok Selatan **—** / **—** / **—** / "Belum ada prediksi" | `predicted_peak: null`, `status: null` |
| Dashboard | Pelanggaran Safe Zone **12** · "Belum ada pembanding" · Zona terlarang 7 · Lewat batas aman 5 | V1 |
| Dashboard | 24 jam terakhir **12** · Puncak **07:00 (3)** · Terbanyak Area Tengah 7, Blok Utara 2, Ramp Masuk 1 | V2 `summary` |
| Dashboard | Prediksi Okupansi "Belum ada prediksi puncak untuk periode ini" | P1 `null` |

Setelah tiga perbaikan UX (bagian 7.2a–7.2c), diukur ulang langsung dari DOM halaman `/violations`:

| Yang diukur | Hasil | Nilai API |
| :--- | :--- | :--- |
| Badge "Pelanggaran" di sidebar | **12** | V1 `total: 12` |
| Label batang chart per jam | `2,3,2,3,2` + `2,3,2,3,2` = **12** | V2 jumlah `total` hari itu = **12** |
| Tick sumbu kanan (orang masuk) | **0 / 3 / 6 / 10** | maks `entries` = **10** |
| Tick sumbu X | 00:00 → 22:00 (bucket dini hari ikut, bukan dipotong) | 15 bucket hari itu |

Halaman lain diuji ulang sebagai regresi: **Dashboard, Okupansi, Live View, Peta Area, Pengaturan** — semuanya tetap tampil normal, tanpa error baru. Dua `net::ERR_ABORTED` di Live View dan Peta Area berasal dari stream HLS pihak ketiga (permintaan dibatalkan saat pindah halaman), bukan dari API.

---

## 9. Keterbatasan yang masih terlihat

1. **Timestamp header masih mock.** Header semua halaman menampilkan "Senin, 16 Nov 2026 · 16:35 WIB" karena `lib/clock.ts` membekukan waktu selama `USE_MOCK=true`, sementara data Pelanggaran/Prediksi sudah asli (10 Des 2026). Akan selesai sendiri setelah `/app-shell` ada dan `USE_MOCK=false`. Selama pengujian ini sengaja dibiarkan agar halaman yang masih mock tetap konsisten.

   > **29 Des 2026:** sudah selesai. `todayWib()` memakai jam sekarang, `MOCK_NOW`/`referenceNow()` dihapus, dan jam header memakai `useNow()` (jam browser). `/app-shell` dihapus dari kontrak — identitas app jadi konstanta lokal `APP_SHELL`.

2. **Endpoint lain masih mock.** `/map`, `/detections`, `/app-shell`, `/cameras/{id}/stream` belum ada di backend mana pun, jadi Peta Area, Riwayat Deteksi, dan snapshot pelanggaran masih memakai data mock. Badge menu "Pelanggaran" **tidak lagi** mock — angkanya dari V1 (lihat 7.2a).

   > **29 Des 2026:** `/map` dan `/detections` (serta `/detections/export`) sudah ada di backend dan dipakai frontend. `/app-shell` dihapus dari kontrak; `/cameras/{id}/stream` (C5) dan `/detections/{id}` (D2) dibatalkan mentor — Live View kini slot kosong dan dialog snapshot memakai item D1. **Tidak ada lagi endpoint yang mock.**

3. **Galeri snapshot Pelanggaran kosong.** Endpoint snapshot belum ada; backend hanya menyimpan `description`.

   > **29 Des 2026:** galeri kini terisi dari `/detections?type=safe_zone_violation&has_snapshot=true`. Yang masih kosong hanya gambarnya, karena `thumbnail_url` di data uji menunjuk host placeholder (`poc-ahm.example.com`) sehingga jatuh ke ikon placeholder.
4. **Backend pending harus jalan di port 8001.** Kalau diarahkan ke 8000 (`develop`), keenam endpoint 404 dan halaman akan error — bukan fallback ke mock, karena path-nya sudah masuk `INTEGRATED_PATH_PATTERNS`.
5. **Belum ada tes otomatis.** Verifikasi masih manual + skrip E2E sementara di luar repo. Kalau endpoint ini segera merge, layak ditambah smoke test di CI.

---

## 10. Cara mengulang uji

```powershell
# 1. Backend pending (dari ..\ahm-backend-pending\backend)
$env:PGOPTIONS = "-c search_path=ahm_pending"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001 `
  --reload --no-access-log --log-level warning --ws none

# 2. Frontend (dari frontend/)
#    .env.local: NEXT_PUBLIC_API_URL=http://localhost:8001/api/v1
npm run dev

# 3. Cek tipe & lint
npx tsc --noEmit
npx eslint .
```

`--reload` wajib di Windows: tanpa itu uvicorn memakai `ProactorEventLoop` dan koneksi async `psycopg` gagal (`InterfaceError`). Alasannya dijelaskan di [`laporan-uji-api.md`](./laporan-uji-api.md) bagian 3.5.

### Bersih-bersih setelah selesai (sudah dijalankan)

```sql
DROP SCHEMA ahm_pending CASCADE;
```

```powershell
git worktree remove ..\ahm-backend-pending
# kembalikan .env.local frontend ke http://localhost:8000/api/v1
```

Yang sudah dilakukan di mesin pengujian:

| Langkah | Hasil |
| :--- | :--- |
| Hentikan backend pending (port 8001) | port tertutup, backend `develop` di 8000 tetap jalan |
| `DROP SCHEMA ahm_pending CASCADE` | `ahm_pending.detections` (77 baris) hilang, `public.detections` tetap **20 baris** |
| `git worktree remove ..\ahm-backend-pending` | worktree terdaftar tinggal satu (repo utama) |
| `.env.local` dikembalikan | `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`, `INTEGRATED_API=true`, `.env.local.bak-8000` dihapus |

Konsekuensi yang sudah diketahui: dengan `.env.local` menunjuk `develop`, halaman **Pelanggaran** dan **Prediksi** menampilkan `Gagal memuat data: Not Found` sampai PR backend masuk. Itu memang kondisi sebelum merge, bukan regresi. Kalau ingin semua halaman tampil normal dengan data mock sementara, set `NEXT_PUBLIC_INTEGRATED_API=false`.

---

## 11. Status

- Kode frontend siap di-commit dan di-PR ke `develop`.
- **Jangan merge PR ini sebelum PR backend (`feat/occupancy-forecast` → `develop`) masuk.** Kalau frontend merge lebih dulu, halaman Pelanggaran dan Prediksi akan 404 di `develop`.
- Dua catatan yang masih perlu keputusan tim backend: **7.1** (agregat prediksi mati bila satu zona kosong) dan **7.3** (tipe float `predicted_utilization_pct`). **7.2 sudah selesai** — frontend kini membaca `bucket.shift`, jadi tidak ada lagi jam shift hardcode.
- Lima temuan dari review browser sudah diperbaiki di branch ini: shift malam hardcode (7.2), badge sidebar (7.2a), total batang chart (7.2b), skala sumbu kanan (7.2c), dan auto-logout saat token kedaluwarsa (7.2d). Setelah perbaikan: badge sidebar = 12 = KPI Total, jumlah label batang chart = 12, dan sesi habis langsung diarahkan ke `/login` dengan keterangan, bukan menampilkan "Gagal memuat…" di tiap kartu.
- Blok hijau "Shift malam" di grafik Dashboard **belum tampil** selama API masih dummy (`shift: null`). Itu perilaku yang benar, bukan regresi: backend menyatakan belum ada jadwal shift. Begitu `VIOLATIONS_NIGHT_SHIFT_START`/`_END` diisi di backend, blok itu muncul sendiri tanpa mengubah frontend.
- `POST /auth/refresh` belum dipakai frontend. Auto-logout dipilih dulu karena paling sederhana; kalau nanti perlu sesi panjang tanpa login ulang, alur refresh bisa ditambahkan di titik yang sama.
- Environment uji sudah dibongkar (lihat bagian 10): port 8001 mati, schema `ahm_pending` dihapus, worktree `ahm-backend-pending` dihapus, `.env.local` kembali ke `http://localhost:8000/api/v1`. Selama PR backend belum masuk, Pelanggaran & Prediksi akan 404 di lokal.
- Audit integrasi lengkap ada di [`audit-integrasi-frontend.md`](./audit-integrasi-frontend.md): 15 endpoint sudah nyata, 5 masih mock karena backend belum punya kodenya, 1 field kontrak yang tadinya diabaikan (`forecasted_zones`) sudah diperbaiki, dan 1 bug tertunda (`todayWib()` masih membekukan tanggal 16 Nov 2026) perlu diselesaikan bersamaan dengan integrasi `/detections`.

> **29 Des 2026:** angka di atas sudah usang. Audit terbaru menyebut **18 endpoint nyata, 0 mock**; `todayWib()` sudah diperbaiki; ditambah dua bug yang muncul setelah data asli dipakai (ekspor CSV kena batas `per_page` 100, dan `floor_plan.image_url` mematahkan `next/image`). Lihat bagian 2.3, 6.2, dan 6.3 di dokumen audit.
