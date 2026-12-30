import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getPredictionZones } from "@/features/prediction/services/prediction-service";
import { queryKeys, type QueryInput } from "@/lib/api";

/** P3 — prediksi puncak per zona untuk tabel halaman Prediksi. */
export function usePredictionZones(params?: QueryInput) {
  return useQuery({
    queryKey: queryKeys.predictions.zones(params),
    queryFn: () => getPredictionZones(params),
    placeholderData: keepPreviousData,
  });
}
