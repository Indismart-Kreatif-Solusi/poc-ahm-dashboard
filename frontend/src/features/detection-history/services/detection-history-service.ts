import type { Detection, DetectionsMeta } from "@/features/detection-history/types";
import type { QueryInput } from "@/lib/api";
import { fetchWithMeta } from "@/lib/fetcher";
import { mockDetections } from "@/mocks/detections-mock";

const DETECTIONS_ENDPOINT = "/detections";

/**
 * D1 — riwayat deteksi.
 * `meta` berisi pagination (page, per_page, total, total_pages).
 * Saat mode mock, `mockDetections` meniru filter & pagination backend.
 */
export function getDetections(params?: QueryInput) {
  return fetchWithMeta<Detection[], DetectionsMeta>(DETECTIONS_ENDPOINT, mockDetections, params);
}
