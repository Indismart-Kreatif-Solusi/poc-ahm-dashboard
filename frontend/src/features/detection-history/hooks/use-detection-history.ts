import { useQuery } from "@tanstack/react-query";

import { getDetectionHistory } from "@/features/detection-history/services/detection-history-service";

export function useDetectionHistory() {
  return useQuery({
    queryKey: ["detection-history"],
    queryFn: getDetectionHistory,
  });
}