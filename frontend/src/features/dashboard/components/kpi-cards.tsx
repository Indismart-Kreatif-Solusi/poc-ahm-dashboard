"use client";

import { ComplianceKpiCard } from "@/features/dashboard/components/compliance-kpi-card";
import { LivePeopleKpiCard } from "@/features/dashboard/components/live-people-kpi-card";
import { OccupancyKpiCard } from "@/features/dashboard/components/occupancy-kpi-card";
import { ViolationsKpiCard } from "@/features/dashboard/components/violations-kpi-card";
import { useDashboardSummary } from "@/features/dashboard/hooks/use-dashboard-summary";
import { Skeleton } from "@/components/ui/skeleton";

const GRID_CLASS = "grid gap-4 sm:grid-cols-2 2xl:grid-cols-4";

export function KpiCards() {
  const { data, isError, error } = useDashboardSummary();

  if (isError) {
    return <p className="text-sm text-status-danger">Gagal memuat ringkasan: {error?.message}</p>;
  }

  if (!data) {
    return (
      <div className={GRID_CLASS}>
        {Array.from({ length: 4 }, (_, index) => (
          <Skeleton key={index} className="h-36 rounded-xl" />
        ))}
      </div>
    );
  }

  return (
    <section aria-label="Ringkasan KPI" className={GRID_CLASS}>
      <OccupancyKpiCard data={data.occupancy} />
      <LivePeopleKpiCard data={data.livePeople} />
      <ViolationsKpiCard data={data.violations} />
      <ComplianceKpiCard data={data.compliance} />
    </section>
  );
}
