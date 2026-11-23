"use client";

import { useState } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { LivePeopleKpiCard } from "@/features/dashboard/components/live-people-kpi-card";
import { OccupancyKpiCard } from "@/features/dashboard/components/occupancy-kpi-card";
import { ViolationsKpiCard } from "@/features/dashboard/components/violations-kpi-card";
import { useDashboardParams } from "@/features/dashboard/hooks/use-dashboard-params";
import { useOccupancySummary } from "@/features/occupancy/hooks/use-occupancy-summary";
import { useOccupancyTimeseries } from "@/features/occupancy/hooks/use-occupancy-timeseries";
import { useViolationsSummary } from "@/features/violations/hooks/use-violations-summary";
import { useViolationsTimeseries } from "@/features/violations/hooks/use-violations-timeseries";
import type { Period } from "@/lib/api";
import { formatClock } from "@/lib/format";

function SummaryFallback({ isError }: { isError: boolean }) {
  if (isError) {
    return <p className="text-sm text-status-danger">Gagal memuat ringkasan.</p>;
  }

  return <Skeleton className="h-36 rounded-xl" />;
}

export function OccupancyKpi() {
  const params = useDashboardParams();
  const { data, isError } = useOccupancySummary(params);
  const { data: timeseries } = useOccupancyTimeseries({ ...params, granularity: "15m" });

  if (!data) return <SummaryFallback isError={isError} />;

  const startTime = timeseries?.series[0]?.bucket_start;

  return (
    <OccupancyKpiCard
      data={data}
      startTime={startTime ? formatClock(startTime) : undefined}
    />
  );
}

export function ViolationsKpi() {
  const params = useDashboardParams();
  const [period, setPeriod] = useState<Period>("today");
  const { data, isError } = useViolationsSummary({ ...params, period });
  const { data: timeseries } = useViolationsTimeseries({
    ...params,
    period,
    // Sparkline tetap per jam untuk periode harian; periode panjang per hari.
    granularity: period === "today" ? "hour" : "day",
  });

  if (!data) return <SummaryFallback isError={isError} />;

  return (
    <ViolationsKpiCard
      data={data}
      series={timeseries?.series.map((bucket) => bucket.total)}
      period={period}
      onPeriodChange={setPeriod}
    />
  );
}

export function KpiCards() {
  return (
    <section aria-label="Ringkasan KPI" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      <OccupancyKpi />
      <LivePeopleKpiCard />
      {/* Kartu ketiga melebar penuh saat baris KPI baru terbagi dua (sm–xl) */}
      <div className="sm:col-span-2 xl:col-span-1">
        <ViolationsKpi />
      </div>
    </section>
  );
}
