import { useMutation, useQueryClient } from "@tanstack/react-query";

import { createZone, updateZone } from "@/features/zones/services/zones-service";
import type { ZonePayload } from "@/features/zones/types";
import { queryKeys } from "@/lib/api";

type SaveZoneInput = {
  /** Kosong = tambah zona (Z2), terisi = ubah zona (Z3). */
  id?: number;
  payload: ZonePayload;
};

/**
 * Z2 / Z3 — simpan zona. Setelah berhasil, data yang menampilkan nama/kapasitas
 * zona ikut dimuat ulang: daftar zona, kamera, dan okupansi.
 */
export function useSaveZone() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ id, payload }: SaveZoneInput) =>
      id ? updateZone(id, payload) : createZone(payload),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.zonesRoot }),
        queryClient.invalidateQueries({ queryKey: queryKeys.cameras.root }),
        queryClient.invalidateQueries({ queryKey: queryKeys.occupancy.root }),
      ]),
  });
}
