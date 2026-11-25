"use client";

import { SlidersHorizontal } from "lucide-react";
import Link from "next/link";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Button } from "@/components/ui/button";
import type { OccupancySummary } from "@/features/occupancy/types";
import { formatNumber } from "@/lib/format";

/**
 * Kartu "Ringkasan": orang di area (dengan persen) dan jumlah kamera online.
 * Tombol di bawah mengarah ke Live View Deteksi, tempat zona & kamera dikelola.
 */
export function SummaryCard({ summary }: { summary: OccupancySummary }) {
  const percent = Math.round(summary.utilization_pct);

  return (
    <DashboardCard title="Ringkasan">
      <div className="grid grid-cols-2 gap-3">
        <StatTile
          value={formatNumber(summary.current_count)}
          caption={`orang di area (${percent}%)`}
        />
        <StatTile
          value={`${summary.cameras.online} / ${summary.cameras.total}`}
          caption="kamera online"
        />
      </div>

      <Button asChild variant="outline" className="w-full gap-2">
        <Link href="/live-view">
          <SlidersHorizontal className="size-4" aria-hidden />
          Kelola zona &amp; kamera
        </Link>
      </Button>
    </DashboardCard>
  );
}

function StatTile({ value, caption }: { value: string; caption: string }) {
  return (
    <div className="rounded-lg bg-muted/60 px-3 py-2.5">
      <p className="text-xl leading-tight font-semibold text-brand-navy tabular-nums">{value}</p>
      <p className="mt-0.5 text-xs text-muted-foreground">{caption}</p>
    </div>
  );
}
