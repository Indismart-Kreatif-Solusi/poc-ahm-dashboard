/* ------------------------------------------------------------------ */
/* P1 — GET /predictions/summary                                       */
/* ------------------------------------------------------------------ */

import type { OccupancyStatus, ZoneRef } from "@/lib/api";

export type PredictedPeak = {
  count: number;
  at: string;
  utilization_pct: number;
};

export type PredictionsSummary = {
  date: string;
  capacity: number;
  predicted_peak: PredictedPeak;
  zones_over_threshold: {
    threshold_pct: number;
    count: number;
    total_zones: number;
    zones: { id: number; name: string; predicted_utilization_pct: number }[];
  };
  /**
   * Akurasi model pada data historis, mis. 93 untuk 93%.
   * Opsional: backend kontrak belum mengirimnya. Bila tidak ada, header kartu
   * hanya menampilkan periode, bukan angka karangan.
   */
  accuracy_pct?: number | null;
  /** Panjang jendela uji akurasi dalam hari, mis. 7 untuk "akurasi 7 hari". */
  accuracy_window_days?: number | null;
  model_version: string;
  generated_at: string;
};

/* ------------------------------------------------------------------ */
/* P2 — GET /predictions/timeseries                                    */
/* ------------------------------------------------------------------ */

export type PredictionPoint = {
  bucket_start: string;
  /** null untuk jam yang belum terjadi. */
  actual: number | null;
  /** null sebelum titik "Sekarang". */
  predicted: number | null;
  lower: number | null;
  upper: number | null;
};

export type PredictionsTimeseries = {
  capacity: number;
  now: { at: string; actual: number };
  /** Lebar rentang prediksi dalam persen (bukan akurasi model). */
  band_pct: number;
  series: PredictionPoint[];
};

/* ------------------------------------------------------------------ */
/* P3 — GET /predictions/zones                                         */
/* ------------------------------------------------------------------ */

/**
 * Satu baris tabel "Prediksi per Zona".
 *
 * `status` memakai ambang yang sama dengan O2 (aman < 85%, waspada 85-89%,
 * kritis >= 90%) tetapi dihitung dari `predicted_utilization_pct`, bukan
 * utilisasi saat ini.
 */
export type PredictionZone = {
  zone: ZoneRef;
  capacity: number;
  current_count: number;
  predicted_peak: number;
  peak_at: string;
  predicted_utilization_pct: number;
  status: OccupancyStatus;
  status_label: string;
};
