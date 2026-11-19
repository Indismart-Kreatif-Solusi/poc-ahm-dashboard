import type { DashboardSummary } from "@/features/dashboard/types";
import { fetchWithMock } from "@/lib/fetcher";
import mockData from "@/mocks/dashboard-summary.json";

// TODO(API): sesuaikan endpoint dengan kontrak backend
const DASHBOARD_SUMMARY_ENDPOINT = "/dashboard/summary";

export function getDashboardSummary() {
  return fetchWithMock<DashboardSummary>(DASHBOARD_SUMMARY_ENDPOINT, mockData as DashboardSummary);
}
