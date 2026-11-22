import type { DetectionHistory } from "@/features/detection-history/types";
import { fetchWithMock } from "@/lib/fetcher";
import mockData from "@/mocks/detection-history.json";

export function getDetectionHistory() {
  return fetchWithMock<DetectionHistory>("/detections/history", mockData as DetectionHistory);
}