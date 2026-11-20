import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getLivePeople } from "@/features/dashboard/services/live-people-service";

export function useLivePeople(areaId: number | null) {
  return useQuery({
    queryKey: ["dashboard", "live-people", areaId ?? "all"],
    queryFn: () => getLivePeople(areaId),
    placeholderData: keepPreviousData, // angka lama tetap tampil saat ganti area, tanpa berkedip
  });
}
