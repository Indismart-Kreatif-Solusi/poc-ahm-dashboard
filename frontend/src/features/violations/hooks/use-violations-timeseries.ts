import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getViolationsTimeseries } from "@/features/violations/services/violations-service";
import { queryKeys, type QueryInput } from "@/lib/api";

/** V2 — pelanggaran per jam per jenis. */
export function useViolationsTimeseries(params?: QueryInput) {
  return useQuery({
    queryKey: queryKeys.violations.timeseries(params),
    queryFn: () => getViolationsTimeseries(params),
    placeholderData: keepPreviousData,
  });
}
