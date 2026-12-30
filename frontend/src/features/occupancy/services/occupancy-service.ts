import type {
  CameraEventCount,
  OccupancySummary,
  OccupancyTimeseries,
  OccupancyZone,
  OccupancyZonesMeta,
} from "@/features/occupancy/types";
import { asMock, type QueryInput } from "@/lib/api";
import { fetchWithMeta, fetchWithMock } from "@/lib/fetcher";
import mockCameraEventCounts from "@/mocks/camera-event-counts.json";
import mockSummary from "@/mocks/occupancy-summary.json";
import mockTimeseries from "@/mocks/occupancy-timeseries.json";
import mockZones from "@/mocks/occupancy-zones.json";

const SUMMARY_ENDPOINT = "/occupancy/summary";
const ZONES_ENDPOINT = "/occupancy/zones";
const TIMESERIES_ENDPOINT = "/occupancy/timeseries";
const CAMERA_EVENT_COUNTS_ENDPOINT = "/cameras/event-counts";

/** O1 — ringkasan okupansi (dipakai card Okupansi dan Live People Count). */
export function getOccupancySummary(params?: QueryInput) {
  return fetchWithMock<OccupancySummary>(
    SUMMARY_ENDPOINT,
    asMock<OccupancySummary>(mockSummary),
    params,
  );
}

/** O2 — okupansi per zona (peta kepadatan dan donut Okupansi per Zona). */
export function getOccupancyZones(params?: QueryInput) {
  return fetchWithMeta<OccupancyZone[], OccupancyZonesMeta>(
    ZONES_ENDPOINT,
    asMock<OccupancyZone[], OccupancyZonesMeta>(mockZones),
    params,
  );
}

/** O3 — deret waktu okupansi (sparkline card). */
export function getOccupancyTimeseries(params?: QueryInput) {
  return fetchWithMock<OccupancyTimeseries>(
    TIMESERIES_ENDPOINT,
    asMock<OccupancyTimeseries>(mockTimeseries),
    params,
  );
}

/** C6 — jumlah event per kamera (kartu Log Deteksi halaman Okupansi). */
export function getCameraEventCounts(params?: QueryInput) {
  return fetchWithMock<CameraEventCount[]>(
    CAMERA_EVENT_COUNTS_ENDPOINT,
    asMock<CameraEventCount[]>(mockCameraEventCounts),
    params,
  );
}
