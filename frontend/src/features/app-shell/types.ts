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
export type { AuthMe } from "@/features/auth/types";

/* ------------------------------------------------------------------ */
/* View model — dipakai komponen layout                                */
/* ------------------------------------------------------------------ */

/** Hanya menu yang punya badge. Angkanya dari data pelanggaran (V1). */
export type NavBadgeKey = "violations";

export type AppShellData = {
  appName: string;
  appSubtitle: string;
  header: { title: string; description: string; updatedAt: string };
};
