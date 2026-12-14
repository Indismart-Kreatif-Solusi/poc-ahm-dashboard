"use client";

import { Gauge, ShieldAlert } from "lucide-react";
import { useState } from "react";

import { CardError } from "@/components/shared/card-error";
import { DashboardCard } from "@/components/shared/dashboard-card";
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

type SummaryFallbackProps = {
  title: string;
  icon: typeof Gauge;
  isError: boolean;
  error?: Error | null;
  onRetry?: () => void;
};

/**
 * Isi kartu KPI saat data belum siap.
 *
 * Kartu tetap dibungkus `DashboardCard` supaya judul dan bingkainya tidak
 * hilang saat error — sebelumnya komponen ini mengembalikan `<p>` telanjang,
 * sehingga slot KPI di grid menyusut jadi teks merah tanpa konteks.
 */
function SummaryFallback({ title, icon, isError, error, onRetry }: SummaryFallbackProps) {
  return (
    <DashboardCard title={title} icon={icon} contentClassName="justify-center">
      {isError ? (
        <CardError
          error={error ?? new Error("Gagal memuat data.")}
          onRetry={onRetry}
        />
      ) : (
        <Skeleton className="h-24 w-full" />
      )}
    </DashboardCard>
  );
}

export function OccupancyKpi() {
  const params = useDashboardParams();
  const { data, isError, error, refetch } = useOccupancySummary(params);
  const { data: timeseries } = useOccupancyTimeseries({ ...params, granularity: "15m" });

  if (!data) {
    return (
      <SummaryFallback
        title="Okupansi Area vs Kapasitas"
        icon={Gauge}
        isError={isError}
        error={error}
        onRetry={() => refetch()}
      />
    );
  }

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
  const { data, isError, error, refetch } = useViolationsSummary({ ...params, period });
  const { data: timeseries } = useViolationsTimeseries({
    ...params,
    period,
    // Sparkline tetap per jam untuk periode harian; periode panjang per hari.
    granularity: period === "today" ? "hour" : "day",
  });

  if (!data) {
    return (
      <SummaryFallback
        title="Pelanggaran Safe Zone"
        icon={ShieldAlert}
        isError={isError}
        error={error}
        onRetry={() => refetch()}
      />
    );
  }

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
