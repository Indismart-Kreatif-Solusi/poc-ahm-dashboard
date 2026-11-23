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
  /** Bertanda: positif = naik (buruk), negatif = turun (baik). */
  change_pct_vs_previous: number;
  previous_label: string;
  by_type: ViolationTypeCount[];
  top_zone: { id: number; name: string; count: number; pct: number };
  top_camera: { id: number; code: string; zone_name: string; count: number };
  rate_per_1000_entries: { value: number; violations: number; entries: number };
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
  shift: string;
};

export type ViolationsTimeseriesSummary = {
  last_24h_total: number;
  period_total: number;
  peak: { bucket_start: string; count: number };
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
