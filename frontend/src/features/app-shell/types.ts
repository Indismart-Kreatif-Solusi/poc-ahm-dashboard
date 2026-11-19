export type NavBadgeKey = "violations" | "notifications" | "cctv";

export type ViewTab = {
  id: string;
  label: string;
};

export type AppShellData = {
  appName: string;
  appSubtitle: string;
  header: { title: string; description: string; updatedAt: string };
  user: { name: string; initials: string; role: string };
  team: { initials: string }[];
  navBadges: Record<NavBadgeKey, number>;
  viewTabs: ViewTab[];
};
