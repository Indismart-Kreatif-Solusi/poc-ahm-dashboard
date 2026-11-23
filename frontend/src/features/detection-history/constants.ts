import type { DetectionFilters } from "@/features/detection-history/filter-types";

export const DEFAULT_PAGE_SIZE = 10;

export const PAGE_SIZE_OPTIONS = [10, 25, 50] as const;

/** Filter awal: tanpa batas apa pun, halaman pertama. */
export const DEFAULT_DETECTION_FILTERS: DetectionFilters = {
  q: "",
  type: "",
  zoneId: null,
  cameraId: null,
  direction: "",
  startDate: "",
  endDate: "",
  page: 1,
  perPage: DEFAULT_PAGE_SIZE,
};

/** Pilihan dropdown "Jenis"; nilainya sama dengan `type` di kontrak D1. */
export const TYPE_OPTIONS = [
  { value: "people_flow", label: "Arus orang" },
  { value: "safe_zone_violation", label: "Pelanggaran safe zone" },
] as const;

/** Pilihan dropdown "Arah". */
export const DIRECTION_OPTIONS = [
  { value: "IN", label: "Masuk (IN)" },
  { value: "OUT", label: "Keluar (OUT)" },
] as const;
