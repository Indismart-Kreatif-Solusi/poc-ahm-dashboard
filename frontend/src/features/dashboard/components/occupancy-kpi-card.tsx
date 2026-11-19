import { Gauge } from "lucide-react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import type { OccupancySummary } from "@/features/dashboard/types";
import { formatNumber } from "@/lib/format";

type StatProps = {
  value: string;
  label: string;
};

function Stat({ value, label }: StatProps) {
  return (
    <div className="text-center">
      <p className="text-lg font-semibold text-brand-navy tabular-nums 2xl:text-2xl">{value}</p>
      <p className="text-xs text-muted-foreground">{label}</p>
    </div>
  );
}

export function OccupancyKpiCard({ data }: { data: OccupancySummary }) {
  return (
    <DashboardCard title="Okupansi Area vs Kapasitas" icon={Gauge}>
      <div className="flex items-start justify-center gap-4 2xl:gap-6">
        <Stat value={formatNumber(data.current)} label="Di area" />
        <Stat value={formatNumber(data.capacity)} label="Kapasitas" />
        <Stat value={`${data.percent}%`} label="Terisi" />
      </div>

      <div>
        <div
          role="progressbar"
          aria-label="Okupansi area"
          aria-valuenow={data.percent}
          aria-valuemin={0}
          aria-valuemax={100}
          className="h-2 overflow-hidden rounded-full bg-muted"
        >
          <div
            className="h-full rounded-full bg-linear-to-r from-brand-ungu via-brand-lavender to-brand-mint"
            style={{ width: `${data.percent}%` }}
          />
        </div>
        <div className="mt-1.5 flex flex-wrap items-center justify-between gap-x-2 text-xs text-muted-foreground">
          <span>{data.startTime}</span>
          <span className="order-last w-full text-center font-medium text-status-warning 2xl:order-none 2xl:w-auto">
            Tertinggi: {data.busiestZone} {data.busiestPercent}%
          </span>
          <span>Sekarang</span>
        </div>
      </div>
    </DashboardCard>
  );
}
