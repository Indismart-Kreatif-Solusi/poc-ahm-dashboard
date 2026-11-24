"use client";

import { ChevronRight, CircleQuestionMark } from "lucide-react";
import Link from "next/link";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { HELP_ITEMS } from "@/features/settings/constants";
import { cn } from "@/lib/utils";

const ITEM_CLASS =
  "flex items-center gap-3 rounded-lg border bg-card px-3 py-3 transition-colors hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none";

/**
 * Kartu Pusat Bantuan: tiga tautan statis sesuai Figma.
 * `mailto:` dirender sebagai `<a>` biasa, sisanya lewat `next/link`.
 */
export function HelpCenterCard() {
  return (
    <DashboardCard title="Pusat Bantuan" icon={CircleQuestionMark} padding="md" className="h-full">
      <ul className="space-y-2.5">
        {HELP_ITEMS.map((item) => {
          const Icon = item.icon;

          const content = (
            <>
              <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-brand-lavender/20 text-brand-ungu">
                <Icon className="size-4" aria-hidden />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-xs font-medium text-brand-navy">{item.title}</span>
                <span className="block text-xs text-muted-foreground">{item.description}</span>
              </span>
              <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
            </>
          );

          return (
            <li key={item.key}>
              {item.external ? (
                <a href={item.href} className={cn(ITEM_CLASS)}>
                  {content}
                </a>
              ) : (
                <Link href={item.href} className={cn(ITEM_CLASS)}>
                  {content}
                </Link>
              )}
            </li>
          );
        })}
      </ul>
    </DashboardCard>
  );
}
