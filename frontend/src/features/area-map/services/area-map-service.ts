import type { AreaMapData } from "@/features/area-map/types";
import { fetchWithMock } from "@/lib/fetcher";
import mockData from "@/mocks/area-map.json";

// TODO(API): sesuaikan endpoint dengan kontrak backend
const AREA_MAP_ENDPOINT = "/area-map";

export function getAreaMap() {
  return fetchWithMock<AreaMapData>(AREA_MAP_ENDPOINT, mockData as AreaMapData);
}
