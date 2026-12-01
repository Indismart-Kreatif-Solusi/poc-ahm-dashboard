import type { OccupancyTimeseriesPoint } from "@/features/occupancy/types";
import type { Granularity } from "@/lib/api";
import { formatDateOnly } from "@/lib/format";

/**
 * Gabungkan bucket 15 menit menjadi per jam.
 *
 * Grafik "Arus Masuk & Keluar" di Figma memakai batang per jam, sedangkan O3
 * untuk periode "hari ini" bisa datang per 15 menit. `in`/`out` dijumlahkan,
 * `occupancy` memakai nilai terakhir di jam tersebut (posisi orang di akhir jam).
 */
export function toHourly(series: OccupancyTimeseriesPoint[]): OccupancyTimeseriesPoint[] {
  const buckets = new Map<string, OccupancyTimeseriesPoint>();

  for (const point of series) {
    // "2026-11-16T06:15:00+07:00" -> "2026-11-16T06"
    const key = point.bucket_start.slice(0, 13);
    const existing = buckets.get(key);

    if (existing) {
      existing.in += point.in;
      existing.out += point.out;
      existing.occupancy = point.occupancy;
    } else {
      buckets.set(key, { ...point });
    }
  }

  return [...buckets.values()];
}

/** Label sumbu X: "06:00" untuk bucket jam/menit, "16 Nov" untuk harian. */
export function axisLabel(iso: string, granularity: Granularity) {
  return granularity === "day" ? formatDateOnly(iso.slice(0, 10)) : iso.slice(11, 16);
}

/** Label lengkap untuk tooltip, mis. "16 Nov 06:00". */
export function tooltipLabel(iso: string, granularity: Granularity) {
  if (granularity === "day") {
    return formatDateOnly(iso.slice(0, 10));
  }

  return `${formatDateOnly(iso.slice(0, 10))} ${iso.slice(11, 16)}`;
}
