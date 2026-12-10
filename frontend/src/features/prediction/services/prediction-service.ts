import type {
  PredictionZone,
  PredictionZoneDto,
  PredictionsSummary,
  PredictionsTimeseries,
} from "@/features/prediction/types";
import { asMock, type QueryInput } from "@/lib/api";
import { fetchWithMock } from "@/lib/fetcher";
import mockSummary from "@/mocks/predictions-summary.json";
import mockTimeseries from "@/mocks/predictions-timeseries.json";
import mockZones from "@/mocks/predictions-zones.json";

const SUMMARY_ENDPOINT = "/predictions/summary";
const TIMESERIES_ENDPOINT = "/predictions/timeseries";
const ZONES_ENDPOINT = "/predictions/zones";

/**
 * Ratakan DTO P3 menjadi baris tabel.
 *
 * Backend mengirim `predicted_peak` sebagai `{ count, at }` (atau `null` bila
 * zona tidak punya prediksi), sedangkan tabel memakai dua kolom terpisah.
 */
function toPredictionZone(row: PredictionZoneDto): PredictionZone {
  return {
    zone: row.zone,
    capacity: row.capacity,
    current_count: row.current_count,
    predicted_peak: row.predicted_peak?.count ?? null,
    peak_at: row.predicted_peak?.at ?? null,
    predicted_utilization_pct: row.predicted_utilization_pct,
    status: row.status,
    status_label: row.status_label,
  };
}

/** P1 — teks "Puncak diperkirakan …" di dashboard (sumber sama dengan halaman Prediksi). */
export function getPredictionsSummary(params?: QueryInput) {
  return fetchWithMock<PredictionsSummary>(
    SUMMARY_ENDPOINT,
    asMock<PredictionsSummary>(mockSummary),
    params,
  );
}

/** P2 — deret okupansi aktual vs prediksi. */
export function getPredictionsTimeseries(params?: QueryInput) {
  return fetchWithMock<PredictionsTimeseries>(
    TIMESERIES_ENDPOINT,
    asMock<PredictionsTimeseries>(mockTimeseries),
    params,
  );
}

/** P3 — prediksi puncak per zona (tabel halaman Prediksi). */
export async function getPredictionZones(params?: QueryInput) {
  const rows = await fetchWithMock<PredictionZoneDto[]>(
    ZONES_ENDPOINT,
    asMock<PredictionZoneDto[]>(mockZones),
    params,
  );

  return rows.map(toPredictionZone);
}
