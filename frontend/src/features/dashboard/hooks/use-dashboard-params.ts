import { useAreaFilter } from "@/features/dashboard/components/area-filter-provider";
import type { QueryInput } from "@/lib/api";

/**
 * Parameter filter global dashboard (chip "Filter area").
 * `zoneId` kosong berarti semua area, dan tidak dikirim ke backend.
 */
export function useDashboardParams(): QueryInput {
  const { areaId } = useAreaFilter();

  return { zoneId: areaId };
}
