import type { CameraStatus, OccupancyStatus } from "@/lib/api";

/* ------------------------------------------------------------------ */
/* DTO — bentuk sesuai kontrak M1 `GET /map`                           */
/* ------------------------------------------------------------------ */

/** Koordinat relatif 0-1 terhadap ukuran gambar denah. */
export type MapPoint = [number, number];

export type MapShape = {
  type: "polygon";
  points: MapPoint[];
};

export type MapZone = {
  id: number;
  name: string;
  current_count: number;
  capacity: number;
  utilization_pct: number;
  status: OccupancyStatus;
  shape: MapShape;
};

export type MapCamera = {
  id: number;
  code: string;
  status: CameraStatus;
  zone_id: number;
  position: { x: number; y: number };
};

export type MapData = {
  floor: { id: number; name: string };
  floor_plan: { image_url: string; width: number; height: number };
  updated_at: string;
  thresholds: { warning_pct: number; critical_pct: number };
  zones: MapZone[];
  cameras: MapCamera[];
};

/* ------------------------------------------------------------------ */
/* View model — dipakai komponen denah                                 */
/* ------------------------------------------------------------------ */

/**
 * Ambang status zona dalam persen. Diambil dari `thresholds` kontrak M1,
 * jadi backend bisa mengubahnya tanpa mengubah kode.
 */
export type RiskThresholds = {
  warning: number;
  danger: number;
};

export type AreaZone = {
  id: number;
  name: string;
  occupancy: number;
  capacity: number;
  percent: number;
  /** Titik polygon (koordinat 0-1) apa adanya dari kontrak, siap digambar sebagai SVG. */
  points: MapPoint[];
};

/** Marker kamera pada denah; juga dipakai sebagai pilihan filter kamera. */
export type AreaCamera = {
  id: number;
  code: string;
  name: string;
  status: CameraStatus;
  zoneId: number;
  position: { x: number; y: number };
};

export type AreaMapData = {
  floor: string;
  updatedAt: string;
  /** Ukuran asli gambar denah, dipakai sebagai `viewBox` SVG overlay zona. */
  floorPlan: { imageUrl: string; width: number; height: number };
  thresholds: RiskThresholds;
  zones: AreaZone[];
  cameras: AreaCamera[];
};
