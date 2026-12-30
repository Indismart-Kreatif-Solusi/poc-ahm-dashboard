import type { Detection, DetectionsMeta } from "@/features/detection-history/types";
import { csvBlob, toCsv } from "@/features/detection-history/utils";
import { buildQueryParams, type QueryInput } from "@/lib/api";
import { apiClient } from "@/lib/api-client";
import { shouldUseRealApi } from "@/lib/constants";
import { fetchWithMeta } from "@/lib/fetcher";
import { mockDetections } from "@/mocks/detections-mock";

const DETECTIONS_ENDPOINT = "/detections";
const EXPORT_ENDPOINT = `${DETECTIONS_ENDPOINT}/export`;

/**
 * Batas `per_page` backend adalah 100, jadi ekspor mode mock meminta seluruh
 * baris sekaligus dengan angka yang jauh di atas total data mock (560 baris).
 */
const MOCK_EXPORT_LIMIT = 100_000;

/**
 * D1 — riwayat deteksi.
 * `meta` berisi pagination (page, per_page, total, total_pages).
 * Saat mode mock, `mockDetections` meniru filter & pagination backend.
 */
export function getDetections(params?: QueryInput) {
  return fetchWithMeta<Detection[], DetectionsMeta>(DETECTIONS_ENDPOINT, mockDetections, params);
}

/**
 * D1 ekspor — unduh CSV sesuai filter aktif.
 *
 * Backend menyiapkan CSV-nya sendiri (`GET /detections/export`) sehingga tidak
 * terbatas `per_page` 100 seperti daftar biasa. Di mode mock, CSV disusun di
 * browser dari seluruh baris hasil filter.
 */
export async function exportDetectionsCsv(
  params?: QueryInput,
): Promise<{ filename: string; blob: Blob }> {
  if (!shouldUseRealApi(EXPORT_ENDPOINT)) {
    const { data } = await getDetections({ ...params, page: 1, perPage: MOCK_EXPORT_LIMIT });

    return { filename: mockFilename(params), blob: csvBlob(toCsv(data)) };
  }

  // `page` & `per_page` hanya milik daftar; endpoint ekspor menolak field asing.
  const query = { ...params };
  delete query.page;
  delete query.perPage;

  const response = await apiClient.get<Blob>(EXPORT_ENDPOINT, {
    params: buildQueryParams(query),
    responseType: "blob",
  });

  return {
    filename: filenameFromDisposition(response.headers["content-disposition"]) ?? mockFilename(params),
    blob: response.data,
  };
}

/** Nama file dari header `Content-Disposition`, mis. `history-deteksi_2026-12-01_2026-12-29.csv`. */
function filenameFromDisposition(header: unknown) {
  if (typeof header !== "string") return undefined;

  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(header);

  return match?.[1]?.trim();
}

/** Rentang tanggal untuk nama file saat CSV disusun di browser. */
function mockFilename(params?: QueryInput) {
  const today = new Date().toISOString().slice(0, 10);
  const start = params?.startDate || today;
  const end = params?.endDate || today;

  return `history-deteksi_${start}_${end}.csv`;
}
