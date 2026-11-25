import type {
  Detection,
  DetectionDetail,
  DetectionsMeta,
} from "@/features/detection-history/types";
import { ApiError, type ApiEnvelope, type QueryInput } from "@/lib/api";
import type { MockResolver } from "@/lib/api/client";

import seedFile from "@/mocks/detections.json";

/**
 * Simulator endpoint D1 `GET /detections` untuk mode mock.
 *
 * Backend belum ada, tetapi toolbar History Deteksi (pencarian, filter, rentang
 * tanggal, pagination) dan galeri Snapshot Pelanggaran harus benar-benar
 * berfungsi supaya bisa diperiksa. Karena itu mock ini meniru perilaku server:
 * menerima parameter yang sama, memfilter, lalu memotong per halaman.
 *
 * Isi `detections.json`:
 * - `violations` — 19 pelanggaran hari ini, ditulis eksplisit supaya jumlah dan
 *   sebarannya sama dengan V1 `violations-summary.json` (7 Ramp Masuk, 6 Area
 *   Tengah, dst.) dan snapshot terbarunya sama dengan desain.
 * - `flow_templates` — contoh event arus orang; sisanya dibangkitkan di sini
 *   sampai total baris = `meta.total`, supaya pagination History Deteksi tetap
 *   masuk akal (560 halaman).
 *
 * Modul ini hanya dipakai saat `USE_MOCK=true` dan bisa dihapus begitu backend siap.
 */

type SeedFile = {
  violations: Detection[];
  flow_templates: Omit<Detection, "id" | "event_code" | "detected_at">[];
  meta: { total: number };
};

const seed = seedFile as unknown as SeedFile;
const TOTAL = seed.meta.total;

// Event terbaru = pelanggaran pertama di JSON (SZ-48213). Event arus orang
// dimulai 11 detik sebelumnya, lalu mundur 11 detik per baris.
const NEWEST_FLOW_AT = new Date(seed.violations[0].detected_at).getTime() - 11_000;
const GAP_MS = 11_000;
const FIRST_FLOW_ID = 912044;
const WIB_OFFSET_MS = 7 * 60 * 60 * 1000;

const pad = (value: number) => String(value).padStart(2, "0");

/** ISO 8601 dengan offset +07:00, sama seperti timestamp dari backend. */
function toWibIso(ms: number) {
  const date = new Date(ms + WIB_OFFSET_MS);

  return (
    `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}` +
    `T${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())}+07:00`
  );
}

function buildDataset(): Detection[] {
  const flowCount = TOTAL - seed.violations.length;

  const flow: Detection[] = Array.from({ length: flowCount }, (_, index) => {
    const template = seed.flow_templates[index % seed.flow_templates.length];
    const id = FIRST_FLOW_ID - index;

    return {
      ...template,
      zone: { ...template.zone },
      camera: { ...template.camera },
      id,
      event_code: `CE-${id}`,
      detected_at: toWibIso(NEWEST_FLOW_AT - index * GAP_MS),
    };
  });

  // Urut menurun berdasarkan waktu, seperti `ORDER BY detected_at DESC` di backend.
  return [...seed.violations.map((row) => ({ ...row })), ...flow].sort((a, b) =>
    b.detected_at.localeCompare(a.detected_at),
  );
}

let dataset: Detection[] | null = null;

function getDataset() {
  dataset ??= buildDataset();
  return dataset;
}

function matches(row: Detection, params: QueryInput | undefined) {
  const keyword = params?.q?.trim().toLowerCase();

  if (keyword) {
    const haystack = `${row.event_code} ${row.camera.code} ${row.camera.name}`.toLowerCase();
    if (!haystack.includes(keyword)) return false;
  }

  if (params?.type && row.type !== params.type) return false;
  if (params?.zoneId !== undefined && params.zoneId !== null && row.zone.id !== params.zoneId) {
    return false;
  }
  if (
    params?.cameraId !== undefined &&
    params.cameraId !== null &&
    row.camera.id !== params.cameraId
  ) {
    return false;
  }
  if (params?.direction && row.direction !== params.direction) return false;
  if (
    params?.hasSnapshot !== undefined &&
    Boolean(row.snapshot_url) !== params.hasSnapshot
  ) {
    return false;
  }

  // Tanggal dibandingkan sebagai "YYYY-MM-DD" WIB, sesuai input type="date".
  const day = row.detected_at.slice(0, 10);
  if (params?.startDate && day < params.startDate) return false;
  if (params?.endDate && day > params.endDate) return false;

  return true;
}

export const mockDetections: MockResolver<Detection[], DetectionsMeta> = (params) => {
  const filtered = getDataset().filter((row) => matches(row, params));

  const perPage = params?.perPage ?? 10;
  const totalPages = Math.max(1, Math.ceil(filtered.length / perPage));
  const page = Math.min(Math.max(params?.page ?? 1, 1), totalPages);
  const start = (page - 1) * perPage;

  return {
    success: true,
    data: filtered.slice(start, start + perPage),
    meta: {
      page,
      per_page: perPage,
      total: filtered.length,
      total_pages: totalPages,
    },
  };
};

/** Simulator D2 `GET /detections/{id}`: item D1 + kotak deteksi & confidence. */
export function mockDetectionDetail(id: number): ApiEnvelope<DetectionDetail> {
  const row = getDataset().find((item) => item.id === id);

  if (!row) {
    throw new ApiError("Deteksi tidak ditemukan", { code: "NOT_FOUND", status: 404 });
  }

  return {
    success: true,
    data: {
      ...row,
      bounding_boxes: row.snapshot_url
        ? [{ x: 0.46, y: 0.4, w: 0.09, h: 0.32, label: "person" }]
        : [],
      confidence: 0.94,
      description: `Terekam kamera ${row.camera.code} di zona ${row.zone.name}`,
    },
  };
}
