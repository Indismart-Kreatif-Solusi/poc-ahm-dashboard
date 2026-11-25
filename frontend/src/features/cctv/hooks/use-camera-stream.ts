import { useQuery } from "@tanstack/react-query";

import { getCameraStream } from "@/features/cctv/services/cameras-service";
import { queryKeys } from "@/lib/api";

/** URL playback diperbarui 1 menit sebelum `expires_at`. */
const EXPIRY_BUFFER_MS = 60_000;
const MIN_REFRESH_MS = 5_000;

/**
 * C5 — URL playback kamera. Hanya diambil kalau kamera bisa di-stream
 * (aktif & online), dan otomatis diperbarui sebelum URL kedaluwarsa.
 */
export function useCameraStream(cameraId: number, enabled: boolean) {
  return useQuery({
    queryKey: queryKeys.cameras.stream(cameraId),
    queryFn: () => getCameraStream(cameraId),
    enabled,
    retry: 1,
    staleTime: Infinity, // URL dianggap valid sampai mendekati expires_at
    refetchInterval: (query) => {
      const expiresAt = query.state.data?.expires_at;
      if (!expiresAt) return false;
      return Math.max(
        new Date(expiresAt).getTime() - Date.now() - EXPIRY_BUFFER_MS,
        MIN_REFRESH_MS,
      );
    },
  });
}
