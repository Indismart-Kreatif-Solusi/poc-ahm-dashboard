import type { ViolationBucket } from "@/features/violations/types";
import type { Granularity } from "@/lib/api";
import { VIOLATION_SERIES } from "@/lib/chart-colors";

const TIME_ZONE = "Asia/Jakarta";

// Timestamp kontrak selalu ISO 8601 dengan offset +07:00, jadi jam WIB
// bisa dibaca langsung dari dua digit setelah "T".
export const hourOf = (iso: string) => Number(iso.slice(11, 13));

/** "2026-11-16T17:00:00+07:00" menjadi "17" */
export const hourLabel = (iso: string) => iso.slice(11, 13);

/** "2026-11-16T17:00:00+07:00" menjadi "17:00" */
export const formatHour = (iso: string) => `${hourLabel(iso)}:00`;

/**
 * Label sumbu X mengikuti granularitas bucket dari backend:
 * - `hour` -> "17"
 * - `15m`  -> "17:15"
 * - `day`  -> "16 Nov"
 */
export function tickLabel(iso: string, granularity: Granularity) {
  if (granularity === "day") {
    return new Intl.DateTimeFormat("id-ID", {
      day: "2-digit",
      month: "short",
      timeZone: TIME_ZONE,
    }).format(new Date(iso));
  }

  return granularity === "15m" ? iso.slice(11, 16) : hourLabel(iso);
}

/** Label lengkap untuk tooltip dan ringkasan footer. */
export function bucketLabel(iso: string, granularity: Granularity) {
  if (granularity === "day") {
    return new Intl.DateTimeFormat("id-ID", {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: TIME_ZONE,
    }).format(new Date(iso));
  }

  return granularity === "15m" ? iso.slice(11, 16) : formatHour(iso);
}

/**
 * Bucket yang ditandai backend sebagai shift malam.
 *
 * Jadwalnya milik backend (`VIOLATIONS_NIGHT_SHIFT_START`/`_END`), bukan
 * konstanta di frontend: kalau frontend menghitung sendiri, penanda shift bisa
 * berbeda diam-diam dengan yang dikirim API. `null` di semua bucket berarti
 * backend belum mengonfigurasi jadwal shift, dan itu memang data apa adanya.
 */
export const isNightShift = (bucket: ViolationBucket) => bucket.shift === "shift_night";

/** Garis "Hari ini" hanya relevan untuk bucket per jam. */
export const isMidnight = (iso: string) => hourOf(iso) === 0;

/** Total pelanggaran pada satu bucket (dari backend). */
export const totalOf = (bucket: ViolationBucket) => bucket.total;

/** Nilai tertinggi antar jenis, dipakai untuk menempelkan label total di atas batang. */
export const peakOf = (bucket: ViolationBucket) =>
  Math.max(...VIOLATION_SERIES.map((series) => bucket.by_type[series.key] ?? 0));

/** Ringkasan "Terbanyak: A 12, B 9, C 7" dari `summary.top_zones`. */
export function formatTopZones(topZones: { name: string; count: number }[]) {
  return topZones.map((zone) => `${zone.name} ${zone.count}`).join(", ");
}
