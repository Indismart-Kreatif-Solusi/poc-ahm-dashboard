"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { LivePeopleKpiCard } from "@/features/dashboard/components/live-people-kpi-card";
import { OccupancyKpiCard } from "@/features/dashboard/components/occupancy-kpi-card";
import { ViolationsKpiCard } from "@/features/dashboard/components/violations-kpi-card";
import { useDashboardSummary } from "@/features/dashboard/hooks/use-dashboard-summary";

function SummaryFallback({ isError }: { isError: boolean }) {
  if (isError) {
    return <p className="text-sm text-status-danger">Gagal memuat ringkasan.</p>;
  }

  return <Skeleton className="h-36 rounded-xl" />;
}

export function KpiCards() {
  const { data, isError } = useDashboardSummary();

  return (
    <section aria-label="Ringkasan KPI" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {data ? <OccupancyKpiCard data={data.occupancy} /> : <SummaryFallback isError={isError} />}
      <LivePeopleKpiCard />
      {data ? <ViolationsKpiCard data={data.violations} /> : <SummaryFallback isError={isError} />}
    </section>
  );
}
