import type {
  AppShellData,
  AppShellDto,
  AuthMe,
  NavigationBadges,
} from "@/features/app-shell/types";
import { asMock } from "@/lib/api/mock";
import { fetchWithMock } from "@/lib/fetcher";
import mockAppShell from "@/mocks/app-shell.json";
import mockAuthMe from "@/mocks/auth-me.json";
import mockBadges from "@/mocks/navigation-badges.json";

const APP_SHELL_ENDPOINT = "/app-shell";
const AUTH_ME_ENDPOINT = "/auth/me";
const NAVIGATION_BADGES_ENDPOINT = "/navigation/badges";

/**
 * Data layout (identitas aplikasi, header, pengguna, badge menu).
 * Tiga endpoint kontrak digabung jadi satu view model supaya komponen layout
 * tidak perlu memanggil tiga query terpisah.
 */
export async function getAppShell(): Promise<AppShellData> {
  const [shell, me, badges] = await Promise.all([
    fetchWithMock<AppShellDto>(APP_SHELL_ENDPOINT, asMock<AppShellDto>(mockAppShell)),
    fetchWithMock<AuthMe>(AUTH_ME_ENDPOINT, asMock<AuthMe>(mockAuthMe)),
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
    user: {
      name: me.full_name,
      initials: me.initials,
      role: `${me.position} · ${me.shift}`,
    },
    navBadges: { violations: badges.violations_today },
  };
}
