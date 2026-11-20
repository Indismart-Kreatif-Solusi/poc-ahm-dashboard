import type { LivePeopleSummary } from "@/features/dashboard/types";
import { fetchWithMock } from "@/lib/fetcher";
import mockData from "@/mocks/live-people.json";

// TODO(API): sesuaikan endpoint dengan kontrak backend.
// Rencana: tanpa parameter untuk semua area, atau ?areaId=<id zona> untuk satu area.
const LIVE_PEOPLE_ENDPOINT = "/dashboard/live-people";

export function getLivePeople(areaId: number | null) {
  const mock = (mockData as Record<string, LivePeopleSummary>)[
    areaId === null ? "all" : String(areaId)
  ];
  const path = areaId === null ? LIVE_PEOPLE_ENDPOINT : `${LIVE_PEOPLE_ENDPOINT}?areaId=${areaId}`;

  return fetchWithMock<LivePeopleSummary>(path, mock);
}
