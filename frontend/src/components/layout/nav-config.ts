import {
  Bell,
  Cctv,
  FileText,
  History,
  LayoutGrid,
  LifeBuoy,
  Map as MapIcon,
  Settings,
  ShieldAlert,
  TrendingUp,
  Users,
  Video,
  type LucideIcon,
} from "lucide-react";

import type { NavBadgeKey } from "@/features/app-shell/types";

export type NavItem = {
  href: string;
  label: string;
  icon: LucideIcon;
  badgeKey?: NavBadgeKey;
};

export type NavGroup = {
  title: string;
  items: NavItem[];
};

// Enam menu sesuai Figma revisi. Halaman lain (Riwayat Deteksi, Notifikasi,
// Kamera CCTV, Laporan) masih ada sebagai rute, tetapi tidak ditampilkan di sidebar.
export const NAV_GROUPS: NavGroup[] = [
  {
    title: "Overview",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: LayoutGrid },
      { href: "/live-view", label: "Live View", icon: Video },
      { href: "/area-map", label: "Peta Area", icon: MapIcon },
      { href: "/occupancy", label: "Okupansi", icon: Users },
      { href: "/violations", label: "Pelanggaran", icon: ShieldAlert, badgeKey: "violations" },
      { href: "/prediction", label: "Prediksi", icon: TrendingUp },
    ],
  },
];

// Footer sidebar hanya "Pengaturan" sesuai Figma.
export const NAV_FOOTER_ITEMS: NavItem[] = [
  { href: "/settings", label: "Pengaturan", icon: Settings },
];

export const ALL_NAV_ITEMS: NavItem[] = [
  ...NAV_GROUPS.flatMap((group) => group.items),
  ...NAV_FOOTER_ITEMS,
];

/**
 * Halaman yang tidak lagi tampil di sidebar (sesuai Figma revisi), tetapi
 * URL-nya tetap hidup supaya tautan lama dan tautan langsung tidak 404.
 */
export const HIDDEN_NAV_ITEMS: NavItem[] = [
  { href: "/detection-history", label: "Riwayat Deteksi", icon: History },
  { href: "/notifications", label: "Notifikasi", icon: Bell },
  { href: "/cctv", label: "Kamera CCTV", icon: Cctv },
  { href: "/reports", label: "Laporan", icon: FileText },
  { href: "/help", label: "Pusat Bantuan", icon: LifeBuoy },
];

/** Semua rute placeholder yang dilayani `app/(app)/[slug]/page.tsx`. */
export const PLACEHOLDER_ITEMS: NavItem[] = [...ALL_NAV_ITEMS, ...HIDDEN_NAV_ITEMS];
