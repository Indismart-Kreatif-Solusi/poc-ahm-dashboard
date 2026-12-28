import type {
  CameraRef,
  DetectionType,
  Direction,
  PaginationMeta,
  ViolationType,
  ZoneRef,
} from "@/lib/api";

/** Satu baris D1 `GET /detections`. */
export type Detection = {
  id: number;
  event_code: string;
  detected_at: string;
  type: DetectionType;
  type_label: string;
  /** null untuk `people_flow`. */
  violation_type: ViolationType | null;
  zone: ZoneRef;
  camera: CameraRef;
  direction: Direction | null;
  snapshot_url: string | null;
  thumbnail_url: string | null;
};

export type DetectionsMeta = PaginationMeta;
