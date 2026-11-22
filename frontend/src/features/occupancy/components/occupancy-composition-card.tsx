"use client";

import { Users } from "lucide-react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { DonutChart, type DonutItem } from "@/components/shared/donut-chart";
import { useCardExpand } from "@/components/shared/expandable-card";
import { Skeleton } from "@/components/ui/skeleton";
import { useDashboardSummary } from "@/features/dashboard/hooks/use-dashboard-summary";
import { useOccupancyComposition } from "@/features/occupancy/hooks/use-occupancy-composition";
import { VIOLATION_SERIES, ZONE_COLORS } from "@/lib/chart-colors";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

export function OccupancyCompositionCard() {
  const composition = useOccupancyComposition();
  const summary = useDashboardSummary();
  const { expanded } = useCardExpand();

  const isError = composition.isError || summary.isError;
  const isReady = composition.data && summary.data;

  let zoneItems: DonutItem[] = [];
  let violationItems: DonutItem[] = [];

  if (composition.data && summary.data) {
    const { violations } = summary.data;

    zoneItems = composition.data.byZone.map((zone, index) => ({
      key: zone.zone,
      label: zone.zone,
      value: zone.count,
      percent: zone.percent,
      color: ZONE_COLORS[index % ZONE_COLORS.length],
    }));

    // Angka pelanggaran diambil dari ringkasan dashboard agar tidak ada dua sumber
    violationItems = VIOLATION_SERIES.map((series) => ({
      key: series.key,
      label: series.label,
      value: violations[series.key],
      percent: violations.total > 0 ? (violations[series.key] / violations.total) * 100 : 0,
      color: series.color,
    }));
  }

  return (
    <DashboardCard
      title="Komposisi Okupansi & Pelanggaran"
      icon={Users}
      meta="(hover untuk detail)"
      className="h-full"
    >
      {isError && <p className="text-sm text-status-danger">Gagal memuat data komposisi.</p>}
      {!isReady && !isError && <Skeleton className="h-64 w-full" />}

      {composition.data && summary.data && (
        <div
          className={cn(
            "grid gap-6 sm:grid-cols-2",
              expanded &&
              "sm:min-h-0 sm:flex-1 sm:grid-rows-[auto_minmax(0,1fr)_auto] sm:gap-x-12 sm:gap-y-0",
          )}
        >
          <DonutChart
            title="Okupansi per Zona"
            items={zoneItems}
            centerValue={formatNumber(composition.data.total)}
            centerLabel="orang"
            unit="orang"
          />
          <DonutChart
            title="Pelanggaran per Jenis (hari ini)"
            items={violationItems}
            centerValue={formatNumber(summary.data.violations.total)}
            centerLabel="pelanggaran"
            unit="pelanggaran"
            showCount
          />
        </div>
      )}
    </DashboardCard>
  );
}
