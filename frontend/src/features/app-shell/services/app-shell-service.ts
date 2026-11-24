import type { AppShellData, AppShellDto, NavigationBadges } from "@/features/app-shell/types";
import { asMock } from "@/lib/api/mock";
import { fetchWithMock } from "@/lib/fetcher";
import mockAppShell from "@/mocks/app-shell.json";
import mockBadges from "@/mocks/navigation-badges.json";

const APP_SHELL_ENDPOINT = "/app-shell";
const NAVIGATION_BADGES_ENDPOINT = "/navigation/badges";

/**
 * Data layout (identitas aplikasi, header, badge menu).
 *
 * Identitas pengguna tidak lagi diambil di sini: sidebar memakai `useAuthMe()`
 * langsung, supaya halaman Pengaturan dan sidebar berbagi satu cache untuk
 * `GET /auth/me` (tidak ada request dobel).
 */
export async function getAppShell(): Promise<AppShellData> {
  const [shell, badges] = await Promise.all([
    fetchWithMock<AppShellDto>(APP_SHELL_ENDPOINT, asMock<AppShellDto>(mockAppShell)),
    fetchWithMock<NavigationBadges>(
      NAVIGATION_BADGES_ENDPOINT,
      asMock<NavigationBadges>(mockBadges),
    ),
  ]);

  return {
    appName: shell.app_name,
    appSubtitle: shell.app_subtitle,
    header: {
      title: shell.header.title,
      description: shell.header.description,
      updatedAt: shell.header.updated_at,
    },
    navBadges: { violations: badges.violations_today },
  };
}
