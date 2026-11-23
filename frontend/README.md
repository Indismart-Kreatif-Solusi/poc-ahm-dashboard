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
└── mocks/                Data dummy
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
