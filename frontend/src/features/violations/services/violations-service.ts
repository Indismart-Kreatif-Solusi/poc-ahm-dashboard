import type { ViolationHourly } from "@/features/violations/types";
import { fetchWithMock } from "@/lib/fetcher";
import mockData from "@/mocks/violations-hourly.json";

export function getViolationsHourly() {
  return fetchWithMock<ViolationHourly[]>("/violations/hourly", mockData as ViolationHourly[]);
}
