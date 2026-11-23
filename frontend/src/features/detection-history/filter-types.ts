import type { Direction, DetectionType } from "@/lib/api";

/** Filter toolbar History Deteksi; satu objek supaya reset cukup sekali. */
export type DetectionFilters = {
  q: string;
  type: DetectionType | "";
  zoneId: number | null;
  cameraId: number | null;
  direction: Direction | "";
  /** Format "YYYY-MM-DD" dari input type="date"; string kosong = tanpa batas. */
  startDate: string;
  endDate: string;
  page: number;
  perPage: number;
};
