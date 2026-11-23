import type { PredictionsSummary, PredictionsTimeseries } from "@/features/prediction/types";
import { asMock, type QueryInput } from "@/lib/api";
import { fetchWithMock } from "@/lib/fetcher";
import mockSummary from "@/mocks/predictions-summary.json";
import mockTimeseries from "@/mocks/predictions-timeseries.json";

const SUMMARY_ENDPOINT = "/predictions/summary";
const TIMESERIES_ENDPOINT = "/predictions/timeseries";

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
