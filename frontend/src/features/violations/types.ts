import type { BreakdownGroupBy, Granularity, ViolationType } from "@/lib/api";

/* ------------------------------------------------------------------ */
/* V1 — GET /violations/summary                                        */
/* ------------------------------------------------------------------ */

export type ViolationTypeCount = {
  type: ViolationType;
  label: string;
  count: number;
};

export type ViolationsSummary = {
  total: number;
  /**
   * Bertanda: positif = naik (buruk), negatif = turun (baik).
   * `null` bila periode pembanding belum punya data.
   */
  change_pct_vs_previous: number | null;
  previous_label: string;
  by_type: ViolationTypeCount[];
  /** `null` bila belum ada pelanggaran pada periode ini. */
  top_zone: { id: number; name: string; count: number; pct: number } | null;
  /** `null` bila belum ada pelanggaran pada periode ini. */
  top_camera: { id: number; code: string; zone_name: string; count: number } | null;
  rate_per_1000_entries: {
    /** `null` bila tidak ada orang masuk (`entries = 0`). */
    value: number | null;
    violations: number;
    entries: number;
  };
};

/* ------------------------------------------------------------------ */
/* V2 — GET /violations/timeseries                                     */
/* ------------------------------------------------------------------ */

export type ViolationByType = Record<ViolationType, number>;

export type ViolationBucket = {
  bucket_start: string;
  total: number;
  by_type: ViolationByType;
  entries: number | null;
  /**
   * `"shift_night"` untuk bucket di jendela shift malam.
   * `null` bila di luar jendela, granularitas `day`, atau jadwal shift belum
   * dikonfigurasi di backend (`VIOLATIONS_NIGHT_SHIFT_*`).
   */
  shift: "shift_night" | null;
};

export type ViolationsTimeseriesSummary = {
  last_24h_total: number;
  period_total: number;
  /** `null` bila semua bucket bernilai 0. */
  peak: { bucket_start: string; count: number } | null;
  top_zones: { id: number; name: string; count: number }[];
};

export type ViolationsTimeseries = {
  granularity: Granularity;
  series: ViolationBucket[];
  summary: ViolationsTimeseriesSummary;
};

/* ------------------------------------------------------------------ */
/* V3 — GET /violations/breakdown                                      */
/* ------------------------------------------------------------------ */

export type ViolationBreakdownItem = {
  key: string | number;
  label: string;
  count: number;
  pct: number;
};

export type ViolationBreakdown = {
  group_by: BreakdownGroupBy;
  total: number;
  items: ViolationBreakdownItem[];
};
