import type { Zone, ZonePayload, ZonesMeta } from "@/features/zones/types";
import { send, type QueryInput } from "@/lib/api";
import { fetchWithMeta } from "@/lib/fetcher";
import { mockCreateZone, mockUpdateZone, mockZones } from "@/mocks/zones-mock";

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
