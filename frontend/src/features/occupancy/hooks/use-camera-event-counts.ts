import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { getCameraEventCounts } from "@/features/occupancy/services/occupancy-service";
import { queryKeys, type QueryInput } from "@/lib/api";

/**
 * C6 — jumlah event per kamera untuk kartu "Log Deteksi".
 *
 * Tidak ikut polling: angkanya per periode (bukan angka live), jadi cukup
 * diambil ulang saat filter area/periode berubah.
 */
export function useCameraEventCounts(params?: QueryInput) {
  return useQuery({
    queryKey: queryKeys.cameras.eventCounts(params),
    queryFn: () => getCameraEventCounts(params),
    placeholderData: keepPreviousData,
  });
}
