# 📊 Progress Report — POC AHM Safety Dashboard

> **Fitur:** [FE][Dashboard] Safety & Okupansi — Revisi (#36), Login Admin (#37), Pengaturan (#46), Peta Area (#40)
> **Branch:** `feature/area-map`
> **Terakhir Diperbarui:** 24 November 2026
> **Status:** dashboard, login, pengaturan, dan peta area selesai; menunggu review desain

---

## 🆕 Login Admin (#37)

> **Branch:** `feature/login` (dari `develop` setelah PR #42)
> **Status:** selesai, siap review

| Komponen | Status | Lokasi |
| :--- | :---: | :--- |
| Layout halaman login (background + logo AHM) | ✅ | `app/(auth)/layout.tsx` |
| Card login | ✅ | `features/auth/components/login-form.tsx` |
| Input Username (ikon user) | ✅ | `components/ui/input.tsx` |
| Input Password + toggle show/hide | ✅ | `features/auth/components/login-form.tsx` |
| Tombol "Masuk" (loading/disabled) | ✅ | idem |
| Teks "Lupa password? Hubungi admin sistem." | ✅ | `app/(auth)/login/page.tsx` |
| Pesan error (401 & 423) | ✅ | `features/auth/messages.ts` |

Lapisan data mengikuti pola yang sama dengan dashboard:

```
mocks/login-mock.ts → features/auth/services → features/auth/hooks → komponen
```

Catatan implementasi:

- **Endpoint A1** ditambahkan lewat `request()` dengan `method: "POST"` dan `body`,
  sehingga mock bisa menerima body dan melempar `ApiError` yang sama seperti backend.
- **Kode error baru** `ACCOUNT_LOCKED` ditambahkan ke `ApiErrorCode`, dan status `423`
  dipetakan di `api-client.ts`.
- **Sesi**: `access_token`, `refresh_token`, dan data user disimpan di localStorage;
  cookie `ahm_session=1` hanya penanda untuk `src/proxy.ts`.
- **`proxy.ts`** (pengganti `middleware.ts` di Next.js 16) menjaga rute `(app)`:
  belum login → `/login`, sudah login membuka `/login` → `/dashboard`.
- **Logo** `public/images/ahm-logo-wordmark.png` adalah hasil crop `ahm-logo.png`
  (578×120) supaya wordmark tampil tanpa margin kosong seperti Figma.
- **Login gagal tidak diulang otomatis** (`retry: false`); pengguna yang memutuskan.

Verifikasi: 14 skenario otomatis lolos (validasi field, 401, 423, toggle password,
redirect, penyimpanan token, proteksi rute dua arah), `tsc`/`eslint`/`next build` bersih,
dan tampilan dicocokkan dengan Figma pada 1440 px serta 390 px.

**Belum ada:** endpoint `POST /auth/refresh` (refresh_token disimpan tapi belum dipakai).

---

## 🆕 Pengaturan (Admin) (#46)

> **Branch:** `feature/settings` (dari `develop` setelah PR #47 & #48)
> **Status:** selesai, siap review

| Komponen | Status | Lokasi |
| :--- | :---: | :--- |
| Card Informasi Pengguna (avatar + nama + jabatan) | ✅ | `features/settings/components/user-info-card.tsx` |
| List/Info Row: Nama, Jabatan, Username, Peran, Login terakhir | ✅ | idem |
| Card Pusat Bantuan (Panduan, FAQ, Hubungi admin) | ✅ | `features/settings/components/help-center-card.tsx` |
| Tombol "Keluar (Logout)" + konfirmasi | ✅ | `features/settings/components/logout-button.tsx` |
| Endpoint A4 `GET /auth/me` | ✅ | `features/auth/services/auth-service.ts` |
| Endpoint A3 `POST /auth/logout` | ✅ | idem + `mocks/logout-mock.ts` |

Acceptance criteria:

- **Logout** menghapus `localStorage` + cookie penanda, lalu redirect ke `/login` ✅
- **Login terakhir** diformat WIB: "Senin, 16 Nov 2026 · 07:58 WIB" ✅

Catatan implementasi:

- **`onSettled`, bukan `onSuccess`** di `use-logout.ts`: kalau backend gagal menjawab,
  pengguna tetap bisa keluar. Yang wajib berhasil adalah pembersihan di browser.
- **`queryClient.clear()`** saat logout, supaya data pengguna sebelumnya tidak
  terbawa ke sesi berikutnya di tab yang sama.
- **`/auth/me` tidak lagi dipanggil dua kali**: `getAppShell()` berhenti mengambil
  identitas pengguna; sidebar dan kartu Pengaturan sama-sama memakai `useAuthMe()`
  dengan satu cache.
- **Token header** ditambahkan di `api-client.ts` (`Authorization: Bearer`), sehingga
  request lain ikut terautentikasi begitu `NEXT_PUBLIC_USE_MOCK=false`.
- **`PageHeader`** mendapat prop `showUpdatedAt` (halaman Pengaturan tidak menampilkan
  timestamp), dan **`DashboardCard`** mendapat `icon` opsional serta `padding="md"`.
- **Pusat Bantuan** memakai tautan statis sesuai task & Figma (chevron kanan).
  "Hubungi admin sistem" → `mailto:`; dua item lain → `/help`.
- **`/settings`** dihapus dari daftar placeholder lewat `IMPLEMENTED_ROUTES`.

Verifikasi: 14 skenario UI + 7 skenario regresi lolos (buka halaman, isi kartu,
dialog konfirmasi, logout menghapus sesi & cookie, redirect, proteksi rute,
mobile tanpa overflow, dashboard & login tidak regresi), `tsc`/`eslint`/`next build`
bersih, dan tampilan dicocokkan dengan Figma (kartu 494/604 px, tinggi 330 px,
padding 24 px, item bantuan 58 px).

**Belum ada:** endpoint `POST /auth/refresh`, dan isi halaman `/help` (masih placeholder).

---

## 🆕 Peta Area (Admin) (#40)

> **Branch:** `feature/area-map` (dari `develop` setelah PR #47 & #48)
> **Status:** selesai, siap review

| Komponen | Status | Lokasi |
| :--- | :---: | :--- |
| Card Denah Parkir (gambar + overlay zona + marker kamera) | ✅ | `features/area-map/components/denah-card.tsx` |
| Overlay polygon per status (aman/waspada/kritis) | ✅ | `features/area-map/components/denah-map.tsx` |
| Marker kamera online/offline | ✅ | idem |
| Legend ambang (Aman < 85%, Waspada 85–89%, Kritis ≥ 90%) | ✅ | `features/area-map/components/map-legend.tsx` |
| Tombol perbesar denah (dialog) | ✅ | `features/area-map/components/denah-card.tsx` |
| Card Zona (tipe + kode kamera, isi/kapasitas, progress bar) | ✅ | `features/area-map/components/zone-list-card.tsx` |
| Card Ringkasan (orang di area %, kamera online) | ✅ | `features/area-map/components/summary-card.tsx` |
| Tombol "Kelola zona & kamera" → `/live-view` | ✅ | idem |
| Endpoint M1 `GET /map` | ✅ | `features/area-map/services/area-map-service.ts` |
| Endpoint O2 `GET /occupancy/zones?period=live` | ✅ | `features/occupancy/` |
| Endpoint O1 `GET /occupancy/summary?period=live` | ✅ | idem |
| Route `/area-map` + hapus dari placeholder | ✅ | `app/(app)/area-map/page.tsx`, `IMPLEMENTED_ROUTES` |

Acceptance criteria:

- **Overlay & marker tetap menempel** saat jendela diubah ukurannya ✅ (koordinat 0–1 + `viewBox` denah)
- **Warna zona ikut berubah** mengikuti data live ✅ (refetch 20 dtk, sama seperti kartu live lain)
- **Hover/klik zona** menampilkan detail (nama, isi/kapasitas, kamera) ✅

Catatan implementasi:

- **Gambar denah** memakai `public/images/floorplan-parking-lot.png` (salinan
  `floor_plan_parking_lot 1.png` dari desain). Overlay tetap sejajar karena
  koordinat zona dihitung sebagai rasio 0–1 terhadap ukuran gambar.
- **Ambang warna** mengikuti task: `RISK_THRESHOLDS = { warning: 85, danger: 90 }`,
  dan nilai `thresholds` di response M1 dipakai komponen (bukan konstanta lokal).
- **WebSocket R1 belum ada** (belum ada infrastruktur), jadi pembaruan live memakai
  polling `refetchInterval` 20 detik — pola yang sama dengan kartu live lain.
- **Filter area** meredupkan zona lain di denah (bukan menghilangkannya) supaya
  konteks ruangan tetap terbaca, dan menyaring daftar zona di kanan.
- **Label zona** menyusut jadi nama saja di layar < 640 px, dan detail zona pindah
  ke bawah denah, supaya peta 316 px tidak tertutup.
- **Legend** di kanan header hanya untuk layar ≥ 1024 px; di bawah itu legend
  turun ke atas denah agar judul tidak terjepit.
- **Angka mock** diselaraskan dengan Figma: Area Tengah 460/500, Ramp Masuk 131/150,
  Blok Utara 302/450, Blok Selatan 307/550, Gerbang Keluar 48/150 → total 1.248/1.800,
  kamera 5/6 online. `zones.json` ikut diperbarui karena dipakai Live View.
- **Progress bar zona memakai persentase asli** (92%, 87%, 67%, 56%, 32%). Di Figma
  kelima bar tergambar sama panjang (≈92% track) karena bar disalin dari baris pertama;
  versi proporsional dipilih supaya panjang bar benar-benar mewakili isi zona.

Verifikasi: 27 skenario UI lolos (3 kartu, legend, 5 zona, 6 marker + CAM-05 offline,
5 progress bar, stat tile, hover/klik detail, dialog perbesar, kesejajaran overlay
1440→1920 & 1440→1100, mobile 390 px tanpa overflow, tanpa console error),
`tsc`/`eslint`/`next build` bersih, plus regresi dashboard & Live View.

**Belum ada:** kanal WebSocket R1 (`occupancy.updated`, `camera.status_changed`).

---

## 📌 Ringkasan Eksekutif

Slicing halaman Dashboard Pemantauan Keselamatan & Okupansi AHM mengacu pada desain Figma `AHM — Dashboard Safety & Okupansi`. Implementasi memakai **Next.js 16 (App Router)**, **TypeScript**, **Tailwind CSS v4**, **shadcn/ui**, **Recharts**, dan **TanStack React Query**, dengan data dummy dari JSON.

Alur data per kartu: **`mocks/*.json` → `services` → `hooks` → komponen**. Satu kartu memakai satu service/hook per endpoint, sehingga penggantian ke API asli tidak menyentuh komponen.

```
┌────────────────────────────────────────────────────────────────┐
│ [✓] Header halaman + sidebar 6 menu (badge 19)                 │
├────────────────────────────────────────────────────────────────┤
│ [✓] Baris 1: 3 kartu KPI (Okupansi, Live People, Pelanggaran)  │
├────────────────────────────────────────────────────────────────┤
│ [✓] Filter area (chip)                                         │
├────────────────────────────────────────────────────────────────┤
│ [✓] Baris 2: Pelanggaran per Jam + Donut Komposisi             │
├────────────────────────────────────────────────────────────────┤
│ [✓] Baris 3: Peta Area + Prediksi Okupansi                     │
├────────────────────────────────────────────────────────────────┤
│ [✓] History Deteksi (selebar penuh)                            │
└────────────────────────────────────────────────────────────────┘
```

---

## 🏗️ Struktur Lapisan Data

| Lapisan | Lokasi | Isi |
| :--- | :--- | :--- |
| Fondasi API | `src/lib/api/` | `client`, `errors`, `mock`, `params`, `query-keys`, `types` |
| Fetcher | `src/lib/fetcher.ts` | `fetchWithMeta`, `fetchWithMock` (mengikuti `NEXT_PUBLIC_USE_MOCK`) |
| Mock | `src/mocks/*.json` | Satu file per endpoint sesuai kontrak |
| Service | `features/*/services/` | Memetakan DTO → view model |
| Hook | `features/*/hooks/` | React Query + `refetchInterval` untuk data live |

Endpoint yang sudah disiapkan mock-nya: **M1** `/map`, **O1–O3** `/occupancy/*`, **V1–V3** `/violations/*`, **P1–P2** `/predictions/*`, **D1** `/detections`, **Z1** `/zones`, plus `app-shell` dan `auth-me`.

Mock khusus: `mocks/detections-mock.ts` adalah simulator endpoint D1 (memfilter, memotong halaman) supaya toolbar History Deteksi benar-benar berfungsi tanpa backend.

---

## 📋 Status Komponen

| Komponen | Status | Lokasi |
| :--- | :---: | :--- |
| Sidebar, Page Header, Logo AHM | ✅ | `components/layout/` |
| Filter area (chip) | ✅ | `features/dashboard/components/area-filter-bar.tsx` |
| KPI: Okupansi, Live People, Pelanggaran | ✅ | `features/dashboard/components/` |
| Pelanggaran per Jam — Jenis | ✅ | `features/violations/components/violations-hourly-chart.tsx` |
| Komposisi Okupansi & Pelanggaran (2 donut) | ✅ | `features/occupancy/components/occupancy-composition-card.tsx` |
| Peta Area — Kepadatan (denah SVG + daftar zona) | ✅ | `features/area-map/components/area-map-card.tsx` |
| Prediksi Okupansi (aktual, prediksi, kapasitas, puncak) | ✅ | `features/prediction/components/occupancy-prediction-card.tsx` |
| History Deteksi (toolbar, tabel, ekspor CSV, pagination) | ✅ | `features/detection-history/components/` |
| Kontrol Live/Jeda peta | ✅ | `components/shared/live-select.tsx` |
| Tooltip navy sesuai Color Guide | ✅ | grafik pelanggaran, donut, prediksi |
| Favicon AHM | ✅ | `src/app/icon.png` |

Catatan implementasi:

- **Warna** hanya lewat token CSS (`--brand-*`, `--status-*`), tanpa hex manual. Pemetaan warna grafik ada di `src/lib/chart-colors.ts`.
- **Peta Area** menggambar polygon dari kontrak (`zones[].shape.points`) sebagai SVG. Polygon persegi panjang digambar sebagai `<rect>` bersudut membulat. Ambang warna zona dibaca dari `thresholds` di response M1 (mock: waspada ≥ 85%, kritis ≥ 90%).
- **Kontrol Live** pada kartu Peta benar-benar mengatur `refetchInterval`, bukan hiasan.
- **Fitur "perbesar kartu" sudah dihapus** karena tidak ada di desain revisi.
- **Responsif** diuji pada 360, 390, 768, dan 1440 px (denah di atas daftar zona, pagination versi ringkas di layar sempit).
- **Setelah pull**, jalankan `npm install` di folder `frontend`.

---

## ⏳ Catatan Terbuka

1. **Angka mock vs Figma.** Angka dashboard dan Peta Area mengikuti Figma dan kini konsisten (total 1.248 dari 1.800), termasuk kapasitas Ramp Masuk **150** dan Blok Utara **450**.
2. **Ambang warna zona.** Aturan saat ini: < 85% aman, 85–89% waspada, ≥ 90% kritis, sesuai task Peta Area. Dashboard memakai ambang yang sama karena berbagi konstanta `RISK_THRESHOLDS`.
3. **Angka pelanggaran.** Kartu KPI dan donut memakai **19**, sedangkan footer grafik Figma menulis 37. Yang dipakai saat ini 19.
4. **"Tanpa APD" di luar scope**, sehingga legend grafik pelanggaran hanya 2 seri (bukan 3 seperti Figma).
5. **Denah.** Halaman `/area-map` memakai gambar floor plan asli dengan overlay polygon. Kartu "Peta Area — Kepadatan" di dashboard masih menggambar kotak karena bentuknya mengikuti `shape.points` di mock, bukan gambar.
6. **Akurasi model** (`accuracy_pct`, `accuracy_window_days`) belum ada di kontrak backend. Field-nya opsional di tipe; bila API tidak mengirimnya, header Prediksi otomatis menampilkan `(hari ini)`.

---

## 🔌 Saat Backend Siap

1. Set `NEXT_PUBLIC_USE_MOCK=false` dan arahkan `NEXT_PUBLIC_API_URL` ke `.../api/v1` (kontrak memakai prefix `/v1`, `.env.local` saat ini masih `/api`).
2. Hapus `src/mocks/detections-mock.ts` dan seluruh `src/mocks/*.json` bila sudah tidak dipakai.
3. Periksa ulang bentuk DTO per endpoint terhadap kontrak; `features/*/types.ts` adalah satu-satunya tempat penyesuaian.

---

## 🛠️ Verifikasi

- `npx tsc --noEmit`: tanpa error.
- `npm run lint`: tanpa error.
- `npx next build`: sukses.
- `/dashboard`: HTTP 200 (desktop 1440 px dan mobile 390 px).
- Semua angka berasal dari `src/mocks/*.json`, tidak ditulis di markup.
