import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getViolationsBreakdown } from "@/features/violations/services/violations-service";
import { queryKeys, type QueryInput } from "@/lib/api";

/**
 * V3 — rekap pelanggaran per jenis/zona/kamera.
 * `params.groupBy` menentukan pengelompokan; tanpa itu backend memakai `type`
 * (dipakai donut "Pelanggaran per Jenis" di dashboard).
 */
export function useViolationsBreakdown(params?: QueryInput) {
  const groupBy = params?.groupBy ?? "type";
  const scoped = { ...params, groupBy };

  return useQuery({
    queryKey: queryKeys.violations.breakdown(scoped),
    queryFn: () => getViolationsBreakdown(scoped),
    placeholderData: keepPreviousData,
  });
}
