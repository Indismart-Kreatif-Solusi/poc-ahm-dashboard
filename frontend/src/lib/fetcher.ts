import { apiClient } from "@/lib/api-client";
import { MOCK_DELAY_MS, USE_MOCK } from "@/lib/constants";

export async function fetchWithMock<T>(path: string, mockData: T): Promise<T> {
  if (USE_MOCK) {
    await new Promise((resolve) => setTimeout(resolve, MOCK_DELAY_MS));
    return mockData;
  }

  const response = await apiClient.get<T>(path);
  return response.data;
}
