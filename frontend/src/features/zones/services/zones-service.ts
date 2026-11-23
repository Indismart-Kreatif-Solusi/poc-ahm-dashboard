import type { Zone, ZonesMeta } from "@/features/zones/types";
import { asMock, type QueryInput } from "@/lib/api";
import { fetchWithMeta } from "@/lib/fetcher";
import mockData from "@/mocks/zones.json";

const ZONES_ENDPOINT = "/zones";

/** Z1 — daftar zona untuk chip "Filter area" dan dropdown Zona. */
export function getZones(params?: QueryInput) {
  return fetchWithMeta<Zone[], ZonesMeta>(
    ZONES_ENDPOINT,
    asMock<Zone[], ZonesMeta>(mockData),
    params,
  );
}
