import { useMutation, useQueryClient } from "@tanstack/react-query";

import { deleteZone } from "@/features/zones/services/zones-service";
import { queryKeys } from "@/lib/api";

/**
 * Z4 — hapus zona.
 *
 * Setelah berhasil, data yang menampilkan nama/kapasitas zona ikut dimuat
 * ulang: daftar zona, kamera, dan okupansi — sama seperti setelah menyimpan
 * zona. Bila backend menolak (409 = masih dipakai kamera), error diteruskan
 * ke dialog.
 */
export function useDeleteZone() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (id: number) => deleteZone(id),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.zonesRoot }),
        queryClient.invalidateQueries({ queryKey: queryKeys.cameras.root }),
        queryClient.invalidateQueries({ queryKey: queryKeys.occupancy.root }),
      ]),
  });
}
