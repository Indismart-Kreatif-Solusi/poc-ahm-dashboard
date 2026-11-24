import { useMutation, useQueryClient } from "@tanstack/react-query";

import { createCamera, updateCamera } from "@/features/cctv/services/cameras-service";
import type { CameraPayload } from "@/features/cctv/types";
import { queryKeys } from "@/lib/api";

type SaveCameraInput = {
  /** Kosong = tambah kamera (C2), terisi = ubah kamera (C3). */
  id?: number;
  payload: CameraPayload;
};

/** C2 / C3 — simpan kamera, lalu muat ulang semua data kamera (grid, tabel, stream). */
export function useSaveCamera() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, payload }: SaveCameraInput) =>
      id ? updateCamera(id, payload) : createCamera(payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.cameras.root }),
  });
}
