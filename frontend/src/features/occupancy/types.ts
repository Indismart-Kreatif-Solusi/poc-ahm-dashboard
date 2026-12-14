import type { CameraStatus, Granularity, OccupancyStatus, ZoneRef } from "@/lib/api";

/* ------------------------------------------------------------------ */
/* O1 — GET /occupancy/summary                                         */
/* ------------------------------------------------------------------ */

export type OccupancyPeak = {
  count: number;
  at: string;
};

export type OccupancyThresholdZones = {
  threshold_pct: number;
  count: number;
  total_zones: number;
  zones: { id: number; name: string; utilization_pct: number }[];
};

export type OccupancySummary = {
  as_of: string;
  current_count: number;
  capacity: number;
  utilization_pct: number;
  /** `null` bila belum ada data pembanding 15 menit sebelumnya. */
  change_15m_pct: number | null;
  /** `null` bila tidak ada deteksi pada periode yang dipilih. */
  peak: OccupancyPeak | null;
  highest_zone: { id: number; name: string; utilization_pct: number };
  entries: { count: number; change_pct_vs_previous: number | null };
  exits: { count: number };
  zones_over_threshold: OccupancyThresholdZones;
  cameras: { online: number; total: number };
};

/* ------------------------------------------------------------------ */
/* O2 — GET /occupancy/zones                                           */
/* ------------------------------------------------------------------ */

export type OccupancyZoneCamera = {
  id: number;
  code: string;
  status: CameraStatus;
};

export type OccupancyZone = {
  zone: ZoneRef;
  capacity: number;
  current_count: number;
  utilization_pct: number;
  /** Porsi orang di zona ini dari total orang di area (dipakai donut). */
  share_of_total_pct: number;
  status: OccupancyStatus;
  status_label: string;
  /** `null` bila zona belum punya deteksi pada periode yang dipilih. */
  peak: OccupancyPeak | null;
  cameras: OccupancyZoneCamera[];
};

export type OccupancyZonesMeta = {
  as_of: string;
  total_current: number;
  total_capacity: number;
};

/* ------------------------------------------------------------------ */
/* O3 — GET /occupancy/timeseries                                      */
/* ------------------------------------------------------------------ */

export type OccupancyTimeseriesPoint = {
  bucket_start: string;
  in: number;
  out: number;
  occupancy: number;
};

export type OccupancyTimeseries = {
  granularity: Granularity;
  now: string;
  series: OccupancyTimeseriesPoint[];
};

/* ------------------------------------------------------------------ */
/* C6 — GET /cameras/event-counts                                      */
/* ------------------------------------------------------------------ */

/**
 * Satu baris kartu "Log Deteksi" halaman Okupansi.
 *
 * `event_count` selalu angka dari backend (kamera offline mengirim 0). Tipe
 * tetap nullable supaya kartu ini juga aman bila backend mengirim null.
 */
export type CameraEventCount = {
  camera: { id: number; code: string; name: string; status: CameraStatus };
  zone: { id: number; name: string };
  event_count: number | null;
};
