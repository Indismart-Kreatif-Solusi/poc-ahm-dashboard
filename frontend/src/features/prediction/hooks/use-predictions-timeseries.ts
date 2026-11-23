import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getPredictionsTimeseries } from "@/features/prediction/services/prediction-service";
import { queryKeys, type QueryInput } from "@/lib/api";

/** P2 — okupansi aktual vs prediksi. */
export function usePredictionsTimeseries(params?: QueryInput) {
  return useQuery({
    queryKey: queryKeys.predictions.timeseries(params),
    queryFn: () => getPredictionsTimeseries(params),
    placeholderData: keepPreviousData,
  });
}
