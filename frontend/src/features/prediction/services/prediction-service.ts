import type { OccupancyPrediction } from "@/features/prediction/types";
import { fetchWithMock } from "@/lib/fetcher";
import mockData from "@/mocks/occupancy-prediction.json";

export function getOccupancyPrediction() {
  return fetchWithMock<OccupancyPrediction>(
    "/occupancy/prediction",
    mockData as OccupancyPrediction,
  );
}