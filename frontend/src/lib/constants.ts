export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

// true = pakai data dummy dari src/mocks, false = pakai API asli
export const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK === "true";

// Simulasi waktu loading saat memakai mock (ms)
export const MOCK_DELAY_MS = 500;

// Default React Query
export const QUERY_CONFIG = {
  staleTime: 30_000, // data dianggap segar selama 30 detik
  retry: 2, // ulangi 2 kali kalau gagal
  refetchInterval: 60_000, // ambil ulang otomatis tiap 1 menit
} as const;
