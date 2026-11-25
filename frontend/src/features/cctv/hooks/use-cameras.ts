import { useQuery } from "@tanstack/react-query";

import { getCameras } from "@/features/cctv/services/cameras-service";
import { queryKeys, type QueryInput } from "@/lib/api";
import { CAMERA_REFETCH_MS } from "@/lib/constants";

/**
 * C1 — daftar kamera. Polling ringan untuk status online/offline
 * (pengganti sementara event `camera.status_changed` dari WebSocket R1).
 */
export function useCameras(params?: QueryInput) {
  const query = useQuery({
    queryKey: queryKeys.cameras.list(params),
    queryFn: () => getCameras(params),
    refetchInterval: CAMERA_REFETCH_MS,
  });

  return { ...query, data: query.data?.data, meta: query.data?.meta };
}
