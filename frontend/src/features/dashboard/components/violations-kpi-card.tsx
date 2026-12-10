"use client";

import { ShieldAlert } from "lucide-react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { DotSparkline } from "@/features/dashboard/components/dot-sparkline";
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { TrendText } from "@/features/dashboard/components/trend-text";
import type { ViolationsSummary } from "@/features/violations/types";
import type { Period } from "@/lib/api";
import { VIOLATION_SERIES } from "@/lib/chart-colors";
import { formatDecimal, formatNumber } from "@/lib/format";

type ViolationsKpiCardProps = {
  data: ViolationsSummary;
  /** Deret total per jam dari V2, dipakai untuk sparkline. */
  series?: number[];
  period: Period;
  onPeriodChange: (period: Period) => void;
};

export function ViolationsKpiCard({
  data,
  series = [],
  period,
  onPeriodChange,
}: ViolationsKpiCardProps) {
  // Pelanggaran naik = buruk (merah), turun = baik (hijau)
  const change = data.change_pct_vs_previous;
  const toneClass = (change ?? 0) > 0 ? "text-status-danger" : "text-status-safe";

  // Contoh: "Zona terlarang 11 · Lewat batas aman 8" (jenis dengan count 0 disembunyikan)
  const detail = VIOLATION_SERIES.map((seriesItem) => {
    const count = data.by_type.find((item) => item.type === seriesItem.key)?.count ?? 0;
    return count > 0 ? `${seriesItem.shortLabel} ${count}` : null;
  })
    .filter(Boolean)
    .join(" · ");

  const periodSelect = (
    <PeriodSelect value={period} onChange={onPeriodChange} label="Pilih periode pelanggaran" />
  );

  return (
    <DashboardCard
      title="Pelanggaran Safe Zone"
      icon={ShieldAlert}
      action={periodSelect}
      contentClassName="justify-center"
    >
      <div className="flex items-end justify-between gap-4">
        <div>
          <p className="text-2xl font-semibold text-brand-navy tabular-nums">
            {formatNumber(data.total)}
          </p>
          {change === null ? (
            <p className="mt-1 text-xs text-muted-foreground">Belum ada pembanding</p>
          ) : (
            <TrendText value={change} className={`mt-1 ${toneClass}`}>
              {formatDecimal(Math.abs(change))}% vs {data.previous_label}
            </TrendText>
          )}
        </div>
        {series.length > 0 && (
          <div className="shrink-0">
            <DotSparkline values={series} />
          </div>
        )}
      </div>

      <p className="text-xs text-muted-foreground">{detail}</p>
    </DashboardCard>
  );
}
