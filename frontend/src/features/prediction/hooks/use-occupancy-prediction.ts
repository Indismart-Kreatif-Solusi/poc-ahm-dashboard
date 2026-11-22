import { useQuery } from "@tanstack/react-query";

import { getOccupancyPrediction } from "@/features/prediction/services/prediction-service";

export function useOccupancyPrediction() {
  return useQuery({
    queryKey: ["occupancy", "prediction"],
    queryFn: getOccupancyPrediction,
  });
}