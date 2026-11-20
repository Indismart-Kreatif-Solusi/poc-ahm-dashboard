import {
  Bell,
  Cctv,
  FileText,
  History,
  LayoutGrid,
  LifeBuoy,
  Map as MapIcon,
  Settings,
  Shield,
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

export const NAV_GROUPS: NavGroup[] = [
  {
    title: "Overview",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: LayoutGrid },
      { href: "/live-view", label: "Live View", icon: Video },
      { href: "/area-map", label: "Peta Area", icon: MapIcon },
      { href: "/occupancy", label: "Okupansi", icon: Users },
      { href: "/violations", label: "Pelanggaran", icon: Shield, badgeKey: "violations" },
      { href: "/prediction", label: "Prediksi", icon: TrendingUp },
      { href: "/detection-history", label: "Riwayat Deteksi", icon: History },
    ],
  },
  {
    title: "Tools",
    items: [
      { href: "/notifications", label: "Notifikasi", icon: Bell, badgeKey: "notifications" },
      { href: "/cctv", label: "Kamera CCTV", icon: Cctv, badgeKey: "cctv" },
      { href: "/reports", label: "Laporan", icon: FileText },
    ],
  },
];

export const NAV_FOOTER_ITEMS: NavItem[] = [
  { href: "/help", label: "Pusat Bantuan", icon: LifeBuoy },
  { href: "/settings", label: "Pengaturan", icon: Settings },
];

export const ALL_NAV_ITEMS: NavItem[] = [
  ...NAV_GROUPS.flatMap((group) => group.items),
  ...NAV_FOOTER_ITEMS,
];
