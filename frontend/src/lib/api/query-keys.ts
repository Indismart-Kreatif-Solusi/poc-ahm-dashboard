import type { QueryInput } from "./params";

// Semua query berbagi awalan "ahm" supaya bisa dibersihkan sekaligus
// (mis. queryClient.invalidateQueries({ queryKey: queryKeys.all })).
const ALL = ["ahm"] as const;

const OCCUPANCY = [...ALL, "occupancy"] as const;
const VIOLATIONS = [...ALL, "violations"] as const;
const PREDICTIONS = [...ALL, "predictions"] as const;
const DETECTIONS = [...ALL, "detections"] as const;
const ZONES = [...ALL, "zones"] as const;
const CAMERAS = [...ALL, "cameras"] as const;

// Parameter ikut masuk ke key supaya ganti area/periode otomatis memicu query baru
// dan cache tiap kombinasi filter tersimpan terpisah.
const withParams = (params?: QueryInput) => params ?? {};

/**
 * Satu sumber query key untuk seluruh aplikasi.
 * Jangan menulis array key langsung di hook, supaya invalidasi tetap konsisten.
 */
export const queryKeys = {
  all: ALL,

  appShell: () => [...ALL, "app-shell"] as const,
  navigationBadges: () => [...ALL, "navigation", "badges"] as const,
  authMe: () => [...ALL, "auth", "me"] as const,
  zones: (params?: QueryInput) => [...ZONES, withParams(params)] as const,
  /** Awalan semua query zona, untuk invalidasi setelah tambah/edit zona. */
  zonesRoot: ZONES,

  cameras: {
    root: CAMERAS,
    list: (params?: QueryInput) => [...CAMERAS, "list", withParams(params)] as const,
    stream: (id: number) => [...CAMERAS, "stream", id] as const,
    /** C6 — jumlah event per kamera (kartu Log Deteksi halaman Okupansi). */
    eventCounts: (params?: QueryInput) => [...CAMERAS, "event-counts", withParams(params)] as const,
  },
  map: (params?: QueryInput) => [...ALL, "map", withParams(params)] as const,

  occupancy: {
    root: OCCUPANCY,
    summary: (params?: QueryInput) => [...OCCUPANCY, "summary", withParams(params)] as const,
    zones: (params?: QueryInput) => [...OCCUPANCY, "zones", withParams(params)] as const,
    timeseries: (params?: QueryInput) => [...OCCUPANCY, "timeseries", withParams(params)] as const,
  },

  violations: {
    root: VIOLATIONS,
    summary: (params?: QueryInput) => [...VIOLATIONS, "summary", withParams(params)] as const,
    timeseries: (params?: QueryInput) => [...VIOLATIONS, "timeseries", withParams(params)] as const,
    breakdown: (params?: QueryInput) => [...VIOLATIONS, "breakdown", withParams(params)] as const,
  },

  predictions: {
    root: PREDICTIONS,
    summary: (params?: QueryInput) => [...PREDICTIONS, "summary", withParams(params)] as const,
    timeseries: (params?: QueryInput) => [...PREDICTIONS, "timeseries", withParams(params)] as const,
    zones: (params?: QueryInput) => [...PREDICTIONS, "zones", withParams(params)] as const,
  },

  detections: {
    root: DETECTIONS,
    list: (params?: QueryInput) => [...DETECTIONS, "list", withParams(params)] as const,
    detail: (id: number) => [...DETECTIONS, "detail", id] as const,
    export: (params?: QueryInput) => [...DETECTIONS, "export", withParams(params)] as const,
  },
};
