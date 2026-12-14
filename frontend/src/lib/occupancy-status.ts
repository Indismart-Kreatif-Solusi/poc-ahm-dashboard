import type { OccupancyStatus } from "@/lib/api";

/**
 * Ambang status zona, dipakai bersama oleh halaman Okupansi (O2) dan
 * Prediksi (P3): aman < 85%, waspada 85-89%, kritis >= 90%.
 */
export const OCCUPANCY_THRESHOLDS = {
  warning: 85,
  critical: 90,
} as const;

/**
 * Gaya per status zona.
 *
 * Warna batang mengikuti Figma: zona aman tetap ungu (warna brand), hanya
 * waspada/kritis yang berubah oranye/merah. Teks status selalu memakai warna
 * status supaya mudah dipindai.
 */
export const OCCUPANCY_STATUS_STYLE: Record<
  OccupancyStatus,
  { label: string; text: string; bar: string }
> = {
  safe: { label: "Aman", text: "text-status-safe", bar: "bg-brand-ungu" },
  warning: { label: "Waspada", text: "text-status-warning", bar: "bg-status-warning" },
  critical: { label: "Kritis", text: "text-status-danger", bar: "bg-status-danger" },
};
