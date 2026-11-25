import type { AreaMapData, MapData } from "@/features/area-map/types";
import { asMock, type QueryInput } from "@/lib/api";
import { fetchWithMock } from "@/lib/fetcher";
import mockData from "@/mocks/map.json";

const MAP_ENDPOINT = "/map";

/**
 * M1 — denah, overlay zona, dan marker kamera.
 * DTO dirapikan menjadi view model yang dipakai komponen denah.
 */
export async function getAreaMap(params?: QueryInput): Promise<AreaMapData> {
  const data = await fetchWithMock<MapData>(MAP_ENDPOINT, asMock<MapData>(mockData), params);

  const zoneNameById = new Map(data.zones.map((zone) => [zone.id, zone.name]));

  return {
    floor: data.floor.name,
    updatedAt: data.updated_at,
    floorPlan: {
      imageUrl: data.floor_plan.image_url,
      width: data.floor_plan.width,
      height: data.floor_plan.height,
    },
    // Ambang dibaca dari response supaya warna zona ikut aturan backend.
    thresholds: {
      warning: data.thresholds.warning_pct,
      danger: data.thresholds.critical_pct,
    },
    zones: data.zones.map((zone) => ({
      id: zone.id,
      name: zone.name,
      occupancy: zone.current_count,
      capacity: zone.capacity,
      percent: zone.utilization_pct,
      points: zone.shape.points,
    })),
    // Nama kamera disusun dari kode + nama zona, mis. "CAM-01 Ramp Masuk",
    // supaya bisa langsung dipakai di dropdown filter tanpa field tambahan.
    cameras: data.cameras.map((camera) => ({
      id: camera.id,
      code: camera.code,
      name: `${camera.code} ${zoneNameById.get(camera.zone_id) ?? ""}`.trim(),
      status: camera.status,
      zoneId: camera.zone_id,
      position: camera.position,
    })),
  };
}
