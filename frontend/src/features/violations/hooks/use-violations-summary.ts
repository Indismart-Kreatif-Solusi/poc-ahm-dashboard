import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getViolationsSummary } from "@/features/violations/services/violations-service";
import { queryKeys, type QueryInput } from "@/lib/api";

/** V1 — ringkasan pelanggaran untuk kartu KPI. */
export function useViolationsSummary(params?: QueryInput) {
  return useQuery({
    queryKey: queryKeys.violations.summary(params),
    queryFn: () => getViolationsSummary(params),
    placeholderData: keepPreviousData,
  });
}
