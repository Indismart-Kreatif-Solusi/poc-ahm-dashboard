# 📊 Progress Report — POC AHM Safety Dashboard

> **Fitur:** [FE][Dashboard] Safety & Okupansi — Revisi (#36)
> **Branch:** `feature/dashboard-ringkasan`
> **Terakhir Diperbarui:** 24 November 2026
> **Status:** slicing dashboard selesai, menunggu review desain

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
- **Peta Area** menggambar polygon dari kontrak (`zones[].shape.points`) sebagai SVG. Polygon persegi panjang digambar sebagai `<rect>` bersudut membulat. Ambang warna zona dibaca dari `thresholds` di response M1 (mock: waspada ≥ 75%, kritis ≥ 90%).
- **Kontrol Live** pada kartu Peta benar-benar mengatur `refetchInterval`, bukan hiasan.
- **Fitur "perbesar kartu" sudah dihapus** karena tidak ada di desain revisi.
- **Responsif** diuji pada 360, 390, 768, dan 1440 px (denah di atas daftar zona, pagination versi ringkas di layar sempit).
- **Setelah pull**, jalankan `npm install` di folder `frontend`.

---

## ⏳ Catatan Terbuka

1. **Angka mock vs Figma.** Angka dashboard mengikuti Figma dan kini konsisten (total 1.248 dari 1.800). Satu kompromi: kapasitas **Ramp Masuk 120** (Figma menulis 150) karena Figma sendiri memberi label 80% untuk 96 orang. Bila tim memilih 150, persen menjadi 64% dan total kapasitas 1.830.
2. **Ambang warna zona.** Figma mewarnai Area Tengah (92%) merah dan Blok Utara (79%) jingga. Aturan saat ini: < 75% aman, 75–89% waspada, ≥ 90% kritis. Perlu konfirmasi tim.
3. **Angka pelanggaran.** Kartu KPI dan donut memakai **19**, sedangkan footer grafik Figma menulis 37. Yang dipakai saat ini 19.
4. **"Tanpa APD" di luar scope**, sehingga legend grafik pelanggaran hanya 2 seri (bukan 3 seperti Figma).
5. **Denah masih kotak**, bukan bentuk asli ruangan, karena polygon di mock berupa persegi panjang. Renderer SVG sudah siap begitu data denah asli tersedia.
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
