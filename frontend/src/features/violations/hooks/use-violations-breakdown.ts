import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getViolationsBreakdown } from "@/features/violations/services/violations-service";
import { queryKeys, type QueryInput } from "@/lib/api";

/** V3 — rekap pelanggaran per jenis (donut dashboard). */
export function useViolationsBreakdown(params?: QueryInput) {
  return useQuery({
    queryKey: queryKeys.violations.breakdown({ ...params, groupBy: "type" }),
    queryFn: () => getViolationsBreakdown({ ...params, groupBy: "type" }),
    placeholderData: keepPreviousData,
  });
}
