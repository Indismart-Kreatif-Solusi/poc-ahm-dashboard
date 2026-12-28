import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getDetections } from "@/features/detection-history/services/detection-history-service";
import { queryKeys, type QueryInput } from "@/lib/api";
import { DETECTION_REFETCH_MS } from "@/lib/constants";

/** D1 — riwayat deteksi. Bertanda "Live", jadi polling lebih rapat. */
export function useDetections(params?: QueryInput, options?: { enabled?: boolean }) {
  const query = useQuery({
    queryKey: queryKeys.detections.list(params),
    queryFn: () => getDetections(params),
    enabled: options?.enabled ?? true,
    placeholderData: keepPreviousData, // tabel tidak berkedip saat ganti filter/halaman
    refetchInterval: DETECTION_REFETCH_MS,
  });

  // `meta` berisi pagination; dibuka di sini supaya komponen tidak menyentuh wrapper.
  return { ...query, data: query.data?.data, meta: query.data?.meta };
}
