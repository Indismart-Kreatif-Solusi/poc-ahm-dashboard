import type { Zone, ZonePayload, ZonesMeta } from "@/features/zones/types";
import { send, type QueryInput } from "@/lib/api";
import { fetchWithMeta } from "@/lib/fetcher";
import { mockCreateZone, mockDeleteZone, mockUpdateZone, mockZones } from "@/mocks/zones-mock";

const ZONES_ENDPOINT = "/zones";

/** Z1 — daftar zona untuk chip "Filter area" dan dropdown Zona. */
export function getZones(params?: QueryInput) {
  return fetchWithMeta<Zone[], ZonesMeta>(ZONES_ENDPOINT, mockZones, params);
}

/** Z2 — tambah zona (Live View → "Tambah zona"). */
export async function createZone(payload: ZonePayload) {
  const { data } = await send<Zone>("POST", ZONES_ENDPOINT, {
    body: payload,
    mock: mockCreateZone,
  });
  return data;
}

/** Z3 — ubah zona (Modal Edit Zona). */
export async function updateZone(id: number, payload: ZonePayload) {
  const { data } = await send<Zone>("PUT", `${ZONES_ENDPOINT}/${id}`, {
    body: payload,
    mock: (body) => mockUpdateZone(id, body),
  });
  return data;
}

/**
 * Z4 — hapus zona.
 *
 * Backend menjawab 204 (tanpa body). Bisa gagal dengan 403 (bukan admin),
 * 404 (zona sudah tidak ada), atau 409 (zona masih dipakai kamera).
 */
export async function deleteZone(id: number) {
  await send<null>("DELETE", `${ZONES_ENDPOINT}/${id}`, {
    mock: () => mockDeleteZone(id),
  });
}
