"use client";

import { Users } from "lucide-react";
import { useState } from "react";

import { CardError } from "@/components/shared/card-error";
import { DashboardCard } from "@/components/shared/dashboard-card";
import { DonutChart, DonutLegend, type DonutItem } from "@/components/shared/donut-chart";
import { Skeleton } from "@/components/ui/skeleton";
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { useDashboardParams } from "@/features/dashboard/hooks/use-dashboard-params";
import { useOccupancyZones } from "@/features/occupancy/hooks/use-occupancy-zones";
import { useViolationsBreakdown } from "@/features/violations/hooks/use-violations-breakdown";
import type { Period } from "@/lib/api";
import { VIOLATION_SERIES, ZONE_COLORS } from "@/lib/chart-colors";
import { formatNumber } from "@/lib/format";

const VIOLATION_COLOR: Record<string, string> = Object.fromEntries(
  VIOLATION_SERIES.map((series) => [series.key, series.color]),
);

// Periode default donut okupansi, sesuai Figma ("Bulan ini").
const DEFAULT_PERIOD: Period = "this_month";

export function OccupancyCompositionCard() {
  const [period, setPeriod] = useState<Period>(DEFAULT_PERIOD);
  const params = useDashboardParams();

  // Donut okupansi mengikuti dropdown periode; donut pelanggaran tetap "hari ini"
  // seperti Figma, supaya angkanya sama dengan kartu KPI Pelanggaran.
  const zones = useOccupancyZones({ ...params, period });
  const violations = useViolationsBreakdown({ ...params, period: "today" });

  const isError = zones.isError || violations.isError;
  const isReady = zones.data && violations.data;

  let zoneItems: DonutItem[] = [];
  let violationItems: DonutItem[] = [];

  if (zones.data && violations.data) {
    // Urut dari zona terpadat, lalu warna diberikan menurut peringkat (Figma).
    zoneItems = [...zones.data]
      .sort((a, b) => b.current_count - a.current_count)
      .map((item, index) => ({
        key: String(item.zone.id),
        label: item.zone.name,
        value: item.current_count,
        percent: item.share_of_total_pct,
        color: ZONE_COLORS[index % ZONE_COLORS.length],
      }));

    // Jenis dengan count 0 (mis. Tanpa APD yang out of scope) tidak digambar
    violationItems = violations.data.items
      .filter((item) => item.count > 0)
      .map((item) => ({
        key: String(item.key),
        label: item.label,
        value: item.count,
        percent: item.pct,
        color: VIOLATION_COLOR[String(item.key)] ?? "var(--brand-lavender)",
      }));
  }

  const periodSelect = (
    <PeriodSelect
      value={period}
      onChange={setPeriod}
      label="Pilih periode komposisi okupansi"
    />
  );

  return (
    <DashboardCard
      title="Komposisi Okupansi & Pelanggaran"
      icon={Users}
      meta="(hover untuk detail)"
      action={periodSelect}
      className="h-full"
      fillHeight
    >
      {isError && (
        <CardError
          error={
            (zones.error ?? violations.error) ?? new Error("Gagal memuat data komposisi.")
          }
          onRetry={() => {
            void zones.refetch();
            void violations.refetch();
          }}
        />
      )}
      {!isReady && !isError && <Skeleton className="h-64 w-full" />}

      {zones.data && violations.data && (
        <div className="flex flex-1 flex-col">
          {/* Dua donut berdampingan, tanpa keterangan di bawah masing-masing */}
          <div className="flex flex-1 items-center">
            <div className="grid w-full gap-6 sm:grid-cols-2 sm:gap-4">
              <DonutChart
                title="Okupansi per Zona"
                items={zoneItems}
                centerValue={formatNumber(zones.meta?.total_current ?? 0)}
                centerLabel="orang"
                unit="orang"
                showLegend={false}
              />
              <DonutChart
                title="Pelanggaran per Jenis (hari ini)"
                items={violationItems}
                centerValue={formatNumber(violations.data.total)}
                centerLabel="pelanggaran"
                unit="pelanggaran"
                showLegend={false}
              />
            </div>
          </div>

          {/* Keterangan mengikuti Figma: satu baris dua kolom tepat di bawah donut,
              zona di kiri dan pelanggaran di kanan, masing-masing satu kolom. */}
          <div className="mt-3 grid gap-y-3 sm:grid-cols-2 sm:gap-x-4">
            <DonutLegend items={zoneItems} />
            <DonutLegend items={violationItems} showCount />
          </div>
        </div>
      )}
    </DashboardCard>
  );
}
