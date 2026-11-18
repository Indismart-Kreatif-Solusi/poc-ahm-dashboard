import { useQuery } from "@tanstack/react-query";

import { getViolationsHourly } from "@/features/violations/services/violations-service";

export function useViolationsHourly() {
  return useQuery({
    queryKey: ["violations", "hourly"],
    queryFn: getViolationsHourly,
  });
}
