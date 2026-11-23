import { useQuery } from "@tanstack/react-query";

import { getZones } from "@/features/zones/services/zones-service";
import { queryKeys } from "@/lib/api";

/** Z1 — daftar zona. Cache-nya dipakai bersama oleh filter area dan dropdown zona. */
export function useZones() {
  const query = useQuery({
    queryKey: queryKeys.zones(),
    queryFn: () => getZones(),
  });

  // Service mengembalikan { data, meta }; hook membukanya supaya komponen
  // cukup memakai `data` (array zona) dan `meta` (total kapasitas).
  return { ...query, data: query.data?.data, meta: query.data?.meta };
}
