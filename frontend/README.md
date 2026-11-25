# AHM Safety Dashboard (poc-ahm-dashboard)

Dashboard frontend untuk memantau keselamatan dan okupansi area AHM.

## Teknologi

- Next.js (App Router) + TypeScript
- Tailwind CSS v4
- shadcn/ui (Radix UI) + Lucide icons
- ESLint + Prettier
- Font: Inter

## Prasyarat

- Node.js 20.9 atau lebih baru
- npm
- Git

## Cara Install

```bash
git clone https://github.com/Indismart-Kreatif-Solusi/poc-ahm-dashboard.git
cd poc-ahm-dashboard
npm install
cp .env.example .env.local
```

Di Windows PowerShell, ganti `cp` dengan `Copy-Item .env.example .env.local`.
Lalu isi nilai di `.env.local` sesuai environment.

## Cara Menjalankan

```bash
npm run dev
```

Buka http://localhost:3000.

## Script

| Perintah         | Fungsi                         |
| ---------------- | ------------------------------ |
| `npm run dev`    | Menjalankan server development |
| `npm run build`  | Build untuk production         |
| `npm run lint`   | Mengecek kode dengan ESLint    |
| `npm run format` | Merapikan kode dengan Prettier |

## Environment Variable

| Nama                   | Keterangan                              | Contoh                      |
| ---------------------- | --------------------------------------- | --------------------------- |
| `NEXT_PUBLIC_API_URL`  | URL backend API                         | `http://localhost:8000/api` |
| `NEXT_PUBLIC_APP_NAME` | Nama aplikasi                           | `AHM Safety Dashboard`      |
| `NEXT_PUBLIC_USE_MOCK` | `true` = data dummy, `false` = API asli | `true`                      |

## Struktur Folder

Struktur menggabungkan pendekatan type-based dan feature-based.

```
src/
├── app/                  Routing dan halaman (App Router)
│   ├── (app)/            Halaman setelah login (sidebar + header)
│   └── (auth)/           Halaman autentikasi (tanpa sidebar)
├── components/
│   ├── ui/               Komponen shadcn/ui
│   ├── layout/           Komponen layout (Sidebar, Header)
│   └── shared/           Komponen reusable lintas fitur (mis. StatusBadge)
├── features/             Kode per fitur
│   └── <nama-fitur>/
│       ├── components/   Komponen khusus fitur
│       ├── hooks/        Hook khusus fitur
│       ├── services/     Pemanggilan API fitur
│       └── types.ts      Tipe data fitur
├── hooks/                Custom hook umum
├── lib/                  API client, utils, constants
├── types/                Tipe global
├── mocks/                Data dummy
└── proxy.ts              Penjaga rute di sisi server (Next.js 16)
```

### Path alias

`@/*` menunjuk ke `src/*`. Contoh:

```tsx
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/shared/status-badge";
```

## Data Layer

- **API client**: `src/lib/api-client.ts` (axios, base URL dari `NEXT_PUBLIC_API_URL`, error dibungkus `ApiError`)
- **React Query**: `QueryProvider` di `src/app/layout.tsx`, default (staleTime, retry, refetchInterval) di `src/lib/constants.ts`
- **Mock data**: file JSON di `src/mocks/`, tipe di `src/features/<fitur>/types.ts`
- **Chart**: Recharts, contoh di `src/features/violations/components/violations-hourly-chart.tsx`

### Mock atau API asli

Diatur lewat `NEXT_PUBLIC_USE_MOCK` di `.env.local`:

- `true`: data dari `src/mocks`
- `false`: data dari `NEXT_PUBLIC_API_URL`

Restart `npm run dev` setelah mengubah env.

### Menambah data fitur baru

1. Tipe di `src/features/<fitur>/types.ts`
2. Data dummy di `src/mocks/<nama>.json`
3. Service: `fetchWithMock<Tipe>("/endpoint", mockData as Tipe)`
4. Hook: `useQuery({ queryKey, queryFn })`

## Autentikasi

Halaman login ada di `/login` (grup rute `(auth)`, tanpa sidebar). Alurnya:

1. Form memvalidasi field wajib, lalu memanggil `POST /auth/login` (endpoint A1).
2. Setelah sukses, sesi disimpan dan pengguna diarahkan ke `/dashboard`.
3. `src/proxy.ts` menjaga rute `(app)`: belum login → `/login`, sudah login → `/dashboard`.

Penyimpanan sesi (`src/features/auth/session.ts`):

- **localStorage** (`ahm.session`): `access_token`, `refresh_token`, data user, dan `expiresAt`.
- **Cookie penanda** (`ahm_session=1`): hanya penanda untuk `proxy.ts`, bukan token.

### Kredensial mock

Saat `NEXT_PUBLIC_USE_MOCK=true`, `src/mocks/login-mock.ts` meniru endpoint A1:

| Username       | Password   | Hasil                                   |
| -------------- | ---------- | --------------------------------------- |
| `rizky.ananda` | `admin123` | Sukses, redirect ke `/dashboard`        |
| `locked.admin` | apa saja   | 423 `ACCOUNT_LOCKED`                    |
| lainnya        | apa saja   | 401 `INVALID_CREDENTIALS`               |

Pesan error dipetakan di `src/features/auth/messages.ts`, jadi teks dari backend
tidak langsung tampil di layar.

### Logout

Tombol **Keluar (Logout)** ada di halaman `/settings` (`src/features/settings/components/logout-button.tsx`),
memakai dialog konfirmasi.

Alur (`src/features/auth/hooks/use-logout.ts`):

1. `POST /auth/logout` dengan `refresh_token` (endpoint A3) — best-effort.
2. **Apa pun hasilnya**, `clearSession()` menghapus localStorage + cookie penanda.
3. `queryClient.clear()` membuang cache data supaya tidak terbawa ke sesi berikutnya.
4. Redirect ke `/login`.

`onSettled` dipakai, bukan `onSuccess`: kalau backend tidak menjawab, pengguna
tetap harus bisa keluar.

### Token pada request lain

`src/lib/api-client.ts` melampirkan `Authorization: Bearer <access_token>` dari
sesi lokal ke setiap request. Karena sesi disimpan di localStorage, header ini
hanya terpasang untuk request yang berjalan di browser (semua data saat ini
diambil lewat React Query di client). Kalau nanti ada server component yang
butuh data terautentikasi, sesi perlu dipindah ke httpOnly cookie.

### Halaman Pengaturan

`/settings` (`src/app/(app)/settings/page.tsx`) berisi dua kartu:

- **Informasi Pengguna** — `GET /auth/me` (A4) lewat `useAuthMe()`, dipakai bersama sidebar.
- **Pusat Bantuan** — tiga tautan statis; daftarnya di `src/features/settings/constants.ts`.
  "Hubungi admin sistem" memakai `mailto:` (ganti `ADMIN_EMAIL` bila alamat resmi sudah ada).

Format "Login terakhir" memakai `formatDateTimeWib()` yang sudah ada.

### Halaman Peta Area

`/area-map` (`src/app/(app)/area-map/page.tsx`) menampilkan denah parkir beserta tiga kartu:

- **Denah Parkir** — gambar floor plan (`public/images/floorplan-parking-lot.png`) dengan overlay
  polygon zona dan marker kamera. Koordinat di kontrak M1 berupa rasio 0–1, jadi overlay tetap
  menempel berapa pun ukuran layar. Tombol perbesar membuka denah yang sama di dialog lebar.
- **Zona** — daftar zona (tipe, kode kamera, isi/kapasitas, progress bar), diurutkan dari
  utilisasi tertinggi.
- **Ringkasan** — orang di area (dengan persen) dan jumlah kamera online, plus tautan
  "Kelola zona & kamera" ke `/live-view`.

Data diambil dari **M1** `GET /map`, **O2** `GET /occupancy/zones?period=live`, dan
**O1** `GET /occupancy/summary?period=live`. Pembaruan live memakai polling
`refetchInterval` (belum ada WebSocket R1), sama seperti kartu live lain.

Ambang warna zona: **< 85% aman, 85–89% waspada, ≥ 90% kritis**
(`RISK_THRESHOLDS` di `src/features/area-map/utils.ts`). Nilai `thresholds` dari response M1
dipakai lebih dulu bila ada.

Hover atau klik zona menampilkan detail (nama, isi/kapasitas, persen, kamera). Di layar
kecil detail pindah ke bawah denah agar peta tidak tertutup.

## Warna Tema

Warna didefinisikan sebagai token di `app/globals.css` dan dipakai sebagai class Tailwind.

- Brand: `bg-brand-ungu`, `bg-brand-lavender`, `bg-brand-teal`, `bg-brand-mint`, `bg-brand-navy`
- Status: `bg-status-danger` (kritis), `bg-status-warning` (waspada), `bg-status-safe` (aman)

Komponen `StatusBadge` (`components/status-badge.tsx`) menampilkan badge status:

```tsx
<StatusBadge status="danger" />
```

## Menambah Komponen shadcn/ui

```bash
npx shadcn@latest add <nama-komponen>
```

## Alur Git

- `main`: branch stabil
- `develop`: branch integrasi
- `feature/*`: branch per fitur, dibuat dari `develop`

Buat Pull Request dengan target `develop`.

```bash
git checkout develop
git pull
git checkout -b feature/nama-fitur
```
