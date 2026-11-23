import { useQuery } from "@tanstack/react-query";

import { getOccupancyZones } from "@/features/occupancy/services/occupancy-service";
import { queryKeys, type QueryInput } from "@/lib/api";
import { LIVE_REFETCH_MS } from "@/lib/constants";

/** O2 — okupansi per zona. Dipakai donut komposisi dan peta kepadatan. */
export function useOccupancyZones(params?: QueryInput) {
  const query = useQuery({
    queryKey: queryKeys.occupancy.zones(params),
    queryFn: () => getOccupancyZones(params),
    refetchInterval: LIVE_REFETCH_MS,
  });

  return { ...query, data: query.data?.data, meta: query.data?.meta };
}
