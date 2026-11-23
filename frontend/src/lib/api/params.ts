import type {
  BreakdownGroupBy,
  Direction,
  Granularity,
  Period,
} from "./types";

/**
 * Parameter query yang dikirim ke backend.
 * Nama di frontend memakai camelCase, nama di URL memakai snake_case
 * sesuai kontrak (bagian 1: period, start_date, end_date, zone_id, ...).
 */
export type QueryInput = Partial<{
  period: Period;
  startDate: string;
  endDate: string;
  zoneId: number | null;
  page: number;
  perPage: number;
  granularity: Granularity;
  includeEntries: boolean;
  date: string;
  floor: string;
  q: string;
  type: string;
  cameraId: number;
  direction: Direction;
  hasSnapshot: boolean;
  sort: string;
  groupBy: BreakdownGroupBy;
}>;

export type QueryParams = Record<string, string | number | boolean>;

const PARAM_NAMES: Record<keyof QueryInput, string> = {
  period: "period",
  startDate: "start_date",
  endDate: "end_date",
  zoneId: "zone_id",
  page: "page",
  perPage: "per_page",
  granularity: "granularity",
  includeEntries: "include_entries",
  date: "date",
  floor: "floor",
  q: "q",
  type: "type",
  cameraId: "camera_id",
  direction: "direction",
  hasSnapshot: "has_snapshot",
  sort: "sort",
  groupBy: "group_by",
};

/**
 * Buang nilai kosong (undefined / null / "") lalu ubah ke nama snake_case.
 * `zone_id` kosong berarti "semua area", jadi memang tidak dikirim.
 */
export function buildQueryParams(input?: QueryInput): QueryParams {
  if (!input) return {};

  const params: QueryParams = {};

  for (const [key, value] of Object.entries(input)) {
    if (value === undefined || value === null || value === "") continue;

    const name = PARAM_NAMES[key as keyof QueryInput];
    if (!name) continue;

    params[name] = value as string | number | boolean;
  }

  return params;
}
