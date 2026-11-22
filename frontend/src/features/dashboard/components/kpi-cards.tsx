"use client";

import { ExpandableCard, useExpandedCardId } from "@/components/shared/expandable-card";
import { Skeleton } from "@/components/ui/skeleton";
import { LivePeopleKpiCard } from "@/features/dashboard/components/live-people-kpi-card";
import { OccupancyKpiCard } from "@/features/dashboard/components/occupancy-kpi-card";
import { ViolationsKpiCard } from "@/features/dashboard/components/violations-kpi-card";
import { useDashboardSummary } from "@/features/dashboard/hooks/use-dashboard-summary";

// Semua id kartu KPI diawali "kpi"
export const isKpiCardId = (id: string | null) => id?.startsWith("kpi") ?? false;

function SummaryFallback({ isError }: { isError: boolean }) {
  if (isError) {
    return <p className="text-sm text-status-danger">Gagal memuat ringkasan.</p>;
  }

  return <Skeleton className="h-36 rounded-xl" />;
}

// Dipisah supaya bisa dipakai di baris KPI maupun di mode diperbesar
export function OccupancyKpi() {
  const { data, isError } = useDashboardSummary();

  if (!data) return <SummaryFallback isError={isError} />;

  return <OccupancyKpiCard data={data.occupancy} />;
}

export function ViolationsKpi() {
  const { data, isError } = useDashboardSummary();

  if (!data) return <SummaryFallback isError={isError} />;

  return <ViolationsKpiCard data={data.violations} />;
}

export function KpiCards() {
  const expandedId = useExpandedCardId();

  // Saat salah satu kartu KPI diperbesar, baris ini disembunyikan (kartunya tampil di bawah filter)
  if (isKpiCardId(expandedId)) return null;

  return (
    <section aria-label="Ringkasan KPI" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      <ExpandableCard id="kpiOccupancy">
        <OccupancyKpi />
      </ExpandableCard>
      <ExpandableCard id="kpiLivePeople">
        <LivePeopleKpiCard />
      </ExpandableCard>
      <ExpandableCard id="kpiViolations">
        <ViolationsKpi />
      </ExpandableCard>
    </section>
  );
}