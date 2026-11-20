import { useQuery } from "@tanstack/react-query";

import { getAreaMap } from "@/features/area-map/services/area-map-service";

export function useAreaMap() {
  return useQuery({
    queryKey: ["area-map"],
    queryFn: getAreaMap,
  });
}
