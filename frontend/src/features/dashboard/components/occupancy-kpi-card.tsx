import { Gauge } from "lucide-react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import type { OccupancySummary } from "@/features/occupancy/types";
import { formatNumber } from "@/lib/format";

type StatProps = {
  value: string;
  label: string;
  className?: string;
};

function Stat({ value, label, className }: StatProps) {
  return (
    <div className={className}>
      <p className="text-xl font-semibold text-brand-navy tabular-nums">{value}</p>
      <p className="text-xs text-muted-foreground">{label}</p>
    </div>
  );
}

type OccupancyKpiCardProps = {
  data: OccupancySummary;
  /** Jam awal deret waktu (O3), mis. "06:00". */
  startTime?: string;
};

export function OccupancyKpiCard({ data, startTime }: OccupancyKpiCardProps) {
  const percent = Math.round(data.utilization_pct);

  return (
    <DashboardCard
      title="Okupansi Area vs Kapasitas"
      icon={Gauge}
      contentClassName="justify-center"
    >
      <div className="grid grid-cols-3">
        <Stat value={formatNumber(data.current_count)} label="Di area" className="text-left" />
        <Stat value={formatNumber(data.capacity)} label="Kapasitas" className="text-center" />
        <Stat value={`${percent}%`} label="Terisi" className="text-right" />
      </div>

      <div>
        <div
          role="progressbar"
          aria-label="Okupansi area"
          aria-valuenow={percent}
          aria-valuemin={0}
          aria-valuemax={100}
          className="h-2 overflow-hidden rounded-full bg-muted"
        >
          <div
            className="h-full rounded-full bg-linear-to-r from-brand-ungu via-brand-lavender to-brand-mint"
            style={{ width: `${percent}%` }}
          />
        </div>
        <div className="mt-1.5 flex items-center justify-between gap-2 text-xs text-muted-foreground">
          <span>{startTime ?? ""}</span>
          <span className="truncate font-medium text-status-warning">
            Tertinggi: {data.highest_zone.name} {data.highest_zone.utilization_pct}%
          </span>
          <span>Sekarang</span>
        </div>
      </div>
    </DashboardCard>
  );
}
