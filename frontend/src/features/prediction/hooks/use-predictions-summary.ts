import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getPredictionsSummary } from "@/features/prediction/services/prediction-service";
import { queryKeys, type QueryInput } from "@/lib/api";

/** P1 — ringkasan prediksi (puncak hari ini). */
export function usePredictionsSummary(params?: QueryInput) {
  return useQuery({
    queryKey: queryKeys.predictions.summary(params),
    queryFn: () => getPredictionsSummary(params),
    placeholderData: keepPreviousData,
  });
}
