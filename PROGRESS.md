# 📊 Progress Report — POC AHM Safety Dashboard

> **Fitur:** [FE][Dashboard] Safety & Okupansi — Revisi (#36)
> **Branch:** `feature/dashboard-ringkasan`
> **Terakhir Diperbarui:** 24 November 2026
> **Status:** slicing dashboard selesai, menunggu review desain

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
