import { useQuery } from "@tanstack/react-query";

import { getDetection } from "@/features/detection-history/services/detection-history-service";
import { queryKeys } from "@/lib/api";

/** D2 — detail satu deteksi (snapshot + kotak deteksi). `null` = tidak mengambil data. */
export function useDetection(id: number | null) {
  return useQuery({
    queryKey: queryKeys.detections.detail(id ?? 0),
    queryFn: () => getDetection(id as number),
    enabled: id !== null,
  });
}
