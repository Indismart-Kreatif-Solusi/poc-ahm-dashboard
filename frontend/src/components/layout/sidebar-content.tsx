"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { AhmLogo } from "@/components/layout/ahm-logo";
import { NAV_FOOTER_ITEMS, NAV_GROUPS, type NavItem } from "@/components/layout/nav-config";
import { InitialsAvatar } from "@/components/shared/initials-avatar";
import { Skeleton } from "@/components/ui/skeleton";
import { useAppShell } from "@/features/app-shell/hooks/use-app-shell";
import type { NavBadgeKey } from "@/features/app-shell/types";
import { useAuthMe } from "@/features/auth/hooks/use-auth-me";
import { useViolationsSummary } from "@/features/violations/hooks/use-violations-summary";
import { cn } from "@/lib/utils";

type NavLinkProps = {
  item: NavItem;
  active: boolean;
  badge?: number;
  onNavigate?: () => void;
};

function NavLink({ item, active, badge, onNavigate }: NavLinkProps) {
  const Icon = item.icon;

  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors",
        active ? "bg-muted font-medium text-brand-navy" : "text-foreground/80 hover:bg-muted/60",
      )}
    >
      <Icon className="size-4 shrink-0 text-muted-foreground" />
      <span className="truncate">{item.label}</span>
      {badge !== undefined && (
        <span className="ml-auto text-xs text-muted-foreground tabular-nums">{badge}</span>
      )}
    </Link>
  );
}

type SidebarContentProps = {
  onNavigate?: () => void;
};

export function SidebarContent({ onNavigate }: SidebarContentProps) {
  const pathname = usePathname();
  const { data } = useAppShell();
  const { data: me } = useAuthMe();
  // Badge "Pelanggaran" diambil dari V1, bukan dari `/navigation/badges` yang
  // belum ada di backend. Tanpa ini sidebar bisa menampilkan angka berbeda
  // dengan kartu Total Pelanggaran di halaman yang sedang dibuka.
  const { data: violations } = useViolationsSummary({ period: "today" });

  const isActive = (href: string) => pathname === href || pathname.startsWith(`${href}/`);
  const badges: Partial<Record<NavBadgeKey, number>> = { violations: violations?.total };
  const getBadge = (key?: NavBadgeKey) => (key ? badges[key] : undefined);

  return (
    <div className="flex h-full flex-col">
      {/* Logo */}
      <div className="flex items-center gap-3 px-2 pb-6">
        <AhmLogo />
        {data ? (
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-brand-navy">{data.appName}</p>
            <p className="truncate text-xs text-muted-foreground">{data.appSubtitle}</p>
          </div>
        ) : (
          <div className="space-y-1.5">
            <Skeleton className="h-4 w-24" />
            <Skeleton className="h-3 w-20" />
          </div>
        )}
      </div>

      {/* Menu utama */}
      <nav aria-label="Menu utama" className="flex-1 space-y-4 overflow-y-auto">
        {NAV_GROUPS.map((group) => (
          <div key={group.title}>
            <p className="px-3 pb-1 text-xs text-muted-foreground">{group.title}</p>
            <div className="space-y-0.5">
              {group.items.map((item) => (
                <NavLink
                  key={item.href}
                  item={item}
                  active={isActive(item.href)}
                  badge={getBadge(item.badgeKey)}
                  onNavigate={onNavigate}
                />
              ))}
            </div>
          </div>
        ))}
      </nav>

      {/* Bawah: bantuan, pengaturan, profil */}
      <div className="space-y-0.5 pt-4">
        {NAV_FOOTER_ITEMS.map((item) => (
          <NavLink
            key={item.href}
            item={item}
            active={isActive(item.href)}
            onNavigate={onNavigate}
          />
        ))}

        <div className="flex items-center gap-3 px-3 pt-3">
          {me ? (
            <>
              <InitialsAvatar initials={me.initials} className="size-8 text-xs" />
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-brand-navy">{me.full_name}</p>
                <p className="truncate text-xs text-muted-foreground">
                  {me.position} · {me.shift}
                </p>
              </div>
            </>
          ) : (
            <>
              <Skeleton className="size-8 rounded-full" />
              <div className="space-y-1.5">
                <Skeleton className="h-4 w-24" />
                <Skeleton className="h-3 w-28" />
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
