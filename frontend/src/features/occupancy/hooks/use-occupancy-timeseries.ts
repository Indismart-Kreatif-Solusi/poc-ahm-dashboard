import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getOccupancyTimeseries } from "@/features/occupancy/services/occupancy-service";
import { queryKeys, type QueryInput } from "@/lib/api";
import { LIVE_REFETCH_MS } from "@/lib/constants";

/** O3 — deret waktu okupansi untuk sparkline (granularity 15m). */
export function useOccupancyTimeseries(params?: QueryInput) {
  return useQuery({
    queryKey: queryKeys.occupancy.timeseries(params),
    queryFn: () => getOccupancyTimeseries(params),
    placeholderData: keepPreviousData,
    refetchInterval: LIVE_REFETCH_MS,
  });
}
