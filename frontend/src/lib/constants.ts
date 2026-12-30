export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

// true = pakai data dummy dari src/mocks, false = pakai API asli
export const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK === "true";

/**
 * Integrasi bertahap. Selama `USE_MOCK` masih `true`, hanya endpoint yang
 * backend-nya sudah siap yang memanggil API asli; endpoint lain tetap memakai
 * mock supaya halaman yang belum didukung backend tidak ikut rusak.
 *
 * Aktifkan lewat `NEXT_PUBLIC_INTEGRATED_API=true`.
 */
export const INTEGRATED_API = process.env.NEXT_PUBLIC_INTEGRATED_API === "true";

// Endpoint backend yang sudah tersedia (lihat laporan uji API).
// Path dinamis ditulis eksplisit agar C5 `/cameras/{id}/stream` yang belum ada
// tidak ikut terpanggil.
const INTEGRATED_PATH_PATTERNS: readonly RegExp[] = [
  /^\/auth\/(login|logout|me|refresh)$/,
  /^\/zones(\/\d+)?$/,
  /^\/cameras(\/\d+)?$/,
  /^\/cameras\/event-counts$/,
  /^\/map$/,
  /^\/detections$/,
  // Ekspor CSV disajikan server; path terpisah dari daftar supaya tipe
  // responsnya tidak tertukar.
  /^\/detections\/export$/,
  /^\/occupancy\/(summary|zones|timeseries)$/,
  /^\/violations\/(summary|timeseries|breakdown)$/,
  /^\/predictions\/(summary|timeseries|zones)$/,
];

/**
 * Tentukan apakah sebuah request memakai backend asli.
 * - `USE_MOCK=false` -> selalu API asli.
 * - `USE_MOCK=true`  -> API asli hanya untuk endpoint yang sudah terintegrasi.
 */
export function shouldUseRealApi(path: string): boolean {
  if (!USE_MOCK) return true;
  if (!INTEGRATED_API) return false;

  return INTEGRATED_PATH_PATTERNS.some((pattern) => pattern.test(path));
}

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
