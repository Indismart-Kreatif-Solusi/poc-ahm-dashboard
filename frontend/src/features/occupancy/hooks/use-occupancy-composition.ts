import { useQuery } from "@tanstack/react-query";

import { getOccupancyComposition } from "@/features/occupancy/services/occupancy-service";

export function useOccupancyComposition() {
  return useQuery({
    queryKey: ["occupancy", "composition"],
    queryFn: getOccupancyComposition,
  });
}
