import type {
  ViolationBreakdown,
  ViolationsSummary,
  ViolationsTimeseries,
} from "@/features/violations/types";
import { asMock, type BreakdownGroupBy, type QueryInput } from "@/lib/api";
import { fetchWithMock } from "@/lib/fetcher";
import mockBreakdownCamera from "@/mocks/violations-breakdown-camera.json";
import mockBreakdownType from "@/mocks/violations-breakdown-type.json";
import mockBreakdownZone from "@/mocks/violations-breakdown-zone.json";
import mockSummary from "@/mocks/violations-summary.json";
import mockTimeseries from "@/mocks/violations-timeseries.json";

const SUMMARY_ENDPOINT = "/violations/summary";
const TIMESERIES_ENDPOINT = "/violations/timeseries";
const BREAKDOWN_ENDPOINT = "/violations/breakdown";

/** V1 — KPI pelanggaran safe zone. */
export function getViolationsSummary(params?: QueryInput) {
  return fetchWithMock<ViolationsSummary>(
    SUMMARY_ENDPOINT,
    asMock<ViolationsSummary>(mockSummary),
    params,
  );
}

/** V2 — pelanggaran per jam, dipecah per jenis. */
export function getViolationsTimeseries(params?: QueryInput) {
  return fetchWithMock<ViolationsTimeseries>(
    TIMESERIES_ENDPOINT,
    asMock<ViolationsTimeseries>(mockTimeseries),
    params,
  );
}

/** Data mock per nilai `group_by`; nilainya sama dengan yang dikirim ke backend. */
const BREAKDOWN_MOCKS: Record<BreakdownGroupBy, unknown> = {
  type: mockBreakdownType,
  zone: mockBreakdownZone,
  camera: mockBreakdownCamera,
};

/**
 * V3 — rekap pelanggaran per jenis/zona/kamera.
 * `group_by` wajib di kontrak; default `type` dipakai donut dashboard.
 */
export function getViolationsBreakdown(params?: QueryInput) {
  const groupBy = params?.groupBy ?? "type";

  return fetchWithMock<ViolationBreakdown>(
    BREAKDOWN_ENDPOINT,
    asMock<ViolationBreakdown>(BREAKDOWN_MOCKS[groupBy]),
    { ...params, groupBy },
  );
}
