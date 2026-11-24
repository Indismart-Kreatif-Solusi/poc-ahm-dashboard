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

/** Kotak deteksi pada snapshot; koordinat relatif 0–1 terhadap ukuran gambar. */
export type BoundingBox = { x: number; y: number; w: number; h: number; label: string };

/** D2 `GET /detections/{id}` — satu item D1 + detail snapshot. */
export type DetectionDetail = Detection & {
  bounding_boxes: BoundingBox[];
  confidence: number;
  description: string;
};
