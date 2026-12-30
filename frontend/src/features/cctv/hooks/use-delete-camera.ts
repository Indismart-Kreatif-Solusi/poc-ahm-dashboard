import { useMutation, useQueryClient } from "@tanstack/react-query";

import { deleteCamera } from "@/features/cctv/services/cameras-service";
import { queryKeys } from "@/lib/api";

/**
 * C4 — hapus kamera.
 *
 * Setelah berhasil, semua data kamera dimuat ulang (grid, tabel, hitungan
 * event). Bila backend menolak (409 = masih dipakai data terkait), error
 * diteruskan apa adanya ke dialog supaya pesannya bisa ditampilkan.
 */
export function useDeleteCamera() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: number) => deleteCamera(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.cameras.root }),
  });
}
