import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getOccupancySummary } from "@/features/occupancy/services/occupancy-service";
import { queryKeys, type QueryInput } from "@/lib/api";
import { LIVE_REFETCH_MS } from "@/lib/constants";

/** O1 — ringkasan okupansi. Bertanda "Live", jadi ikut polling. */
export function useOccupancySummary(params?: QueryInput) {
  return useQuery({
    queryKey: queryKeys.occupancy.summary(params),
    queryFn: () => getOccupancySummary(params),
    placeholderData: keepPreviousData, // angka lama tetap tampil saat ganti area/periode
    refetchInterval: LIVE_REFETCH_MS,
  });
}
