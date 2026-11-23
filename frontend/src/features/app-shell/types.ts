/* ------------------------------------------------------------------ */
/* DTO — bentuk sesuai kontrak                                         */
/* ------------------------------------------------------------------ */

/** `GET /app-shell` — identitas aplikasi dan header halaman. */
export type AppShellDto = {
  app_name: string;
  app_subtitle: string;
  header: { title: string; description: string; updated_at: string };
  team: { initials: string }[];
};

/** `GET /auth/me` — pengguna yang sedang login (dipakai sidebar). */
export type AuthMe = {
  id: number;
  username: string;
  full_name: string;
  initials: string;
  avatar_url: string | null;
  role: string;
  role_label: string;
  position: string;
  shift: string;
  last_login_at: string;
};

/** `GET /navigation/badges` — angka kecil di menu sidebar. */
export type NavigationBadges = {
  violations_today: number;
  cameras_offline: number;
};

/* ------------------------------------------------------------------ */
/* View model — dipakai komponen layout                                */
/* ------------------------------------------------------------------ */

/** Hanya menu yang punya badge di kontrak. */
export type NavBadgeKey = "violations";

export type AppShellData = {
  appName: string;
  appSubtitle: string;
  header: { title: string; description: string; updatedAt: string };
  user: { name: string; initials: string; role: string };
  navBadges: Record<NavBadgeKey, number>;
};
