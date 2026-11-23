import { useQuery } from "@tanstack/react-query";

import { getAreaMap } from "@/features/area-map/services/area-map-service";
import { LIVE_REFETCH_MS } from "@/lib/constants";
import { queryKeys } from "@/lib/api";

/**
 * M1 — denah area. Kartu ini bertanda "Live", jadi ikut polling.
 * `live: false` menghentikan polling saat pengguna memilih "Jeda".
 */
export function useAreaMap({ live = true }: { live?: boolean } = {}) {
  return useQuery({
    queryKey: queryKeys.map(),
    queryFn: () => getAreaMap(),
    refetchInterval: live ? LIVE_REFETCH_MS : false,
  });
}
