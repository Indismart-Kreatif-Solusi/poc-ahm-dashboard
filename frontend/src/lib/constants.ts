export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

// true = pakai data dummy dari src/mocks, false = pakai API asli
export const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK === "true";

// Simulasi waktu loading saat memakai mock (ms)
export const MOCK_DELAY_MS = 500;

// Default React Query.
// refetchInterval sengaja tidak dipasang global: hanya card "Live" yang perlu
// polling, dan intervalnya diatur per query (lihat LIVE_REFETCH_MS di bawah).
export const QUERY_CONFIG = {
  staleTime: 30_000, // data dianggap segar selama 30 detik
  retry: 2, // ulangi 2 kali kalau gagal
} as const;

// Polling sementara sebelum WebSocket (R1) tersedia.
// Kontrak bagian 3.9: O1/O2 tiap 15-30 detik, D1 tiap 5-10 detik.
export const LIVE_REFETCH_MS = 20_000; // okupansi ringkasan + per zona (card bertanda "Live")
export const DETECTION_REFETCH_MS = 8_000; // riwayat deteksi / pelanggaran terbaru
export const CAMERA_REFETCH_MS = 30_000; // status online/offline kamera (C1), sebelum event camera.status_changed
