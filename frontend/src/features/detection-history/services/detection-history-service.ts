import type {
  Detection,
  DetectionDetail,
  DetectionsMeta,
} from "@/features/detection-history/types";
import type { QueryInput } from "@/lib/api";
import { fetchWithMeta, fetchWithMock } from "@/lib/fetcher";
import { mockDetectionDetail, mockDetections } from "@/mocks/detections-mock";

const DETECTIONS_ENDPOINT = "/detections";

/**
 * D1 — riwayat deteksi.
 * `meta` berisi pagination (page, per_page, total, total_pages).
 * Saat mode mock, `mockDetections` meniru filter & pagination backend.
 */
export function getDetections(params?: QueryInput) {
  return fetchWithMeta<Detection[], DetectionsMeta>(DETECTIONS_ENDPOINT, mockDetections, params);
}

/** D2 — detail satu deteksi untuk "Buka snapshot" / "Lihat snapshot". */
export function getDetection(id: number) {
  return fetchWithMock<DetectionDetail>(`${DETECTIONS_ENDPOINT}/${id}`, () =>
    mockDetectionDetail(id),
  );
}
