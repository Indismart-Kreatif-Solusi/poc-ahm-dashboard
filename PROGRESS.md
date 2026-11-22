# 📊 Progress Report — POC AHM Safety Dashboard
> **Fitur:** [FE - (Dashboard) Slicing halaman ringkasan Safety & Okupansi (#11)](https://github.com/Indismart-Kreatif-Solusi/poc-ahm-dashboard/issues/11)  
> **Branch:** `feature/dashboard-ringkasan`  
> **Terakhir Diperbarui:** 22 November 2026  
> **Estimasi Progress Keseluruhan:** **~95% — siap review**

---

## 📌 Ringkasan Eksekutif

Slicing halaman Dashboard Pemantauan Keselamatan & Okupansi AHM mengacu pada desain Figma (`AHM — Dashboard Safety & Okupansi`). Implementasi memakai **Next.js 16 (App Router)**, **TypeScript**, **Tailwind CSS v4**, **shadcn/ui**, **Recharts**, dan **TanStack React Query** dengan data dummy (JSON). Pola data per kartu: `mocks/*.json` → `services` → `hooks` → komponen (satu kartu = satu service, siap diganti API).

```
┌────────────────────────────────────────────────────────────────────────┐
│ [✓] Header & Sidebar Navigasi                                           │
├────────────────────────────────────────────────────────────────────────┤
│ [✓] Row 1: 3 Kartu KPI (Okupansi, Live People, Pelanggaran)            │
├────────────────────────────────────────────────────────────────────────┤
│ [✓] Filter Area Interaktif                                              │
├────────────────────────────────────────────────────────────────────────┤
│ [✓] Row 2: Pelanggaran per Jam + Donut Komposisi                        │
├────────────────────────────────────────────────────────────────────────┤
│ [✓] Row 3: Peta Area + Prediksi Okupansi + History Deteksi              │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 📋 Status Komponen

| Komponen | Status | Lokasi |
| :--- | :---: | :--- |
| Sidebar, Page Header, Logo AHM | ✅ | `components/layout/` |
| Filter Area | ✅ | `features/dashboard/components/area-filter-bar.tsx` |
| KPI: Okupansi, Live People, Pelanggaran | ✅ | `features/dashboard/components/` |
| Pelanggaran per Jam | ✅ | `features/violations/components/violations-hourly-chart.tsx` |
| Donut Komposisi (tooltip hover) | ✅ | `features/occupancy/components/occupancy-composition-card.tsx` |
| **Peta Area** (denah + zona + daftar) | ✅ | `features/area-map/components/area-map-card.tsx` |
| **Prediksi Okupansi** (aktual, prediksi, kapasitas, puncak) | ✅ | `features/prediction/components/occupancy-prediction-card.tsx` |
| **History Deteksi** (tabel + status flag) | ✅ | `features/detection-history/components/detection-history-card.tsx` |
| **Perbesar kartu** (8 kartu, animasi halus, `Esc` untuk menutup) | ✅ | `components/shared/expandable-card.tsx`, `features/dashboard/components/dashboard-widgets.tsx` |
| Tooltip navy sesuai Color Guide | ✅ | grafik jam, donut, prediksi |
| Favicon AHM | ✅ | `src/app/icon.png` |

Catatan implementasi:
- **Warna** memakai token CSS (`--brand-*`, `--status-*`) sesuai Color Guide, tanpa hex manual.
- **Peta Area** memakai posisi zona dalam persen (`bounds` di `mocks/area-map.json`), jadi mudah dikalibrasi. Ambang risiko ada di satu tempat: `features/area-map/utils.ts`.
- **Responsif** diuji untuk 1366–1920 px, dan tampilan mobile dirapikan (denah di atas daftar zona, label grafik dijarangkan, teks tidak lebih kecil dari 12–13 px).
- Helper `clsx` + `tailwind-merge`. **Setelah pull jalankan `npm install` di folder `frontend`.**

---

## ⏳ Catatan Terbuka

1. Sidebar: pencocokan detail jarak dan ukuran dengan Figma masih dalam pengecekan.
2. Polishing mobile (360 px) untuk kartu KPI, filter area, Komposisi, History, dan menu sidebar menunggu hasil review.
3. Perlu konfirmasi tim: ambang warna zona (90% dan 75%), angka 19 versus 37 pelanggaran, dan status KPI ke-4 (Compliance Rate).
4. Scroll kecil di layar 1366×768 (tinggi frame Figma 1080 px) dibiarkan, belum ada keputusan lain.

---

## 🛠️ Verifikasi

- `npm run lint`: tanpa error.
- `npm run build`: sukses.
- Semua angka berasal dari file JSON di `src/mocks/`, tidak ditulis di markup.