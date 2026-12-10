import type { AppShellData, AppShellDto } from "@/features/app-shell/types";
import { asMock } from "@/lib/api/mock";
import { fetchWithMock } from "@/lib/fetcher";
import mockAppShell from "@/mocks/app-shell.json";

const APP_SHELL_ENDPOINT = "/app-shell";

/**
 * Data layout (identitas aplikasi dan header).
 *
 * Identitas pengguna tidak diambil di sini: sidebar memakai `useAuthMe()`
 * langsung, supaya halaman Pengaturan dan sidebar berbagi satu cache untuk
 * `GET /auth/me` (tidak ada request dobel).
 *
 * Badge menu juga tidak di sini: angkanya berasal dari data pelanggaran
 * (`useViolationsSummary`), bukan endpoint badge terpisah yang belum ada.
 */
export async function getAppShell(): Promise<AppShellData> {
  const shell = await fetchWithMock<AppShellDto>(APP_SHELL_ENDPOINT, asMock<AppShellDto>(mockAppShell));

  return {
    appName: shell.app_name,
    appSubtitle: shell.app_subtitle,
    header: {
      title: shell.header.title,
      description: shell.header.description,
      updatedAt: shell.header.updated_at,
    },
  };
}
