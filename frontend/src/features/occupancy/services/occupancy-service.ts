import type { OccupancyComposition } from "@/features/occupancy/types";
import { fetchWithMock } from "@/lib/fetcher";
import mockData from "@/mocks/occupancy-composition.json";

export function getOccupancyComposition() {
  return fetchWithMock<OccupancyComposition>(
    "/occupancy/composition",
    mockData as OccupancyComposition,
  );
}
