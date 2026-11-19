import type { AppShellData } from "@/features/app-shell/types";
import { fetchWithMock } from "@/lib/fetcher";
import mockData from "@/mocks/app-shell.json";

// TODO(API): sesuaikan endpoint dengan kontrak backend
const APP_SHELL_ENDPOINT = "/app-shell";

export function getAppShell() {
  return fetchWithMock<AppShellData>(APP_SHELL_ENDPOINT, mockData as AppShellData);
}
