"use client";

import { Activity } from "lucide-react";

import { CardError } from "@/components/shared/card-error";
import { DashboardCard } from "@/components/shared/dashboard-card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useAreaFilter } from "@/features/dashboard/components/area-filter-provider";
import { MiniBars } from "@/features/dashboard/components/mini-bars";
import { TrendText } from "@/features/dashboard/components/trend-text";
import { ALL_AREAS_LABEL } from "@/features/dashboard/constants";
import { useOccupancySummary } from "@/features/occupancy/hooks/use-occupancy-summary";
import { useOccupancyTimeseries } from "@/features/occupancy/hooks/use-occupancy-timeseries";
import { useZones } from "@/features/zones/hooks/use-zones";
import { formatClock, formatDecimal, formatNumber } from "@/lib/format";

const ALL_VALUE = "all";
const TREND_WINDOW_MINUTES = 15; // sesuai nama field change_15m_pct

export function LivePeopleKpiCard() {
  const { areaId, setAreaId } = useAreaFilter();
  const params = { zoneId: areaId };
  const summary = useOccupancySummary(params);
  const timeseries = useOccupancyTimeseries({ ...params, granularity: "15m" as const });
  const { data: zones } = useZones();

  const data = summary.data;
  const isError = summary.isError || timeseries.isError;

  const areaSelect = (
    <Select
      value={areaId === null ? ALL_VALUE : String(areaId)}
      onValueChange={(value) => setAreaId(value === ALL_VALUE ? null : Number(value))}
    >
      <SelectTrigger size="sm" aria-label="Pilih area" className="text-xs data-[size=sm]:h-6">
        <SelectValue />
      </SelectTrigger>
      <SelectContent position="popper" align="end">
        <SelectItem value={ALL_VALUE}>{ALL_AREAS_LABEL}</SelectItem>
        {zones?.map((zone) => (
          <SelectItem key={zone.id} value={String(zone.id)}>
            {zone.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );

  return (
    <DashboardCard title="Live People Count" icon={Activity} action={areaSelect}>
      {isError && (
        <CardError
          error={
            (summary.error ?? timeseries.error) ?? new Error("Gagal memuat data live count.")
          }
          onRetry={() => {
            void summary.refetch();
            void timeseries.refetch();
          }}
        />
      )}
      {!data && !isError && <Skeleton className="h-20 w-full" />}

      {data && (
        <>
          <div className="flex items-end justify-between gap-4">
            <div>
              <p className="text-2xl font-semibold text-brand-navy tabular-nums">
                {formatNumber(data.current_count)}
              </p>
              {data.change_15m_pct === null ? (
                <p className="mt-1 text-xs text-muted-foreground">
                  Belum ada pembanding {TREND_WINDOW_MINUTES} mnt
                </p>
              ) : (
                <TrendText
                  value={data.change_15m_pct}
                  className={`mt-1 ${data.change_15m_pct >= 0 ? "text-brand-teal" : "text-muted-foreground"}`}
                >
                  {formatDecimal(Math.abs(data.change_15m_pct))}% ({TREND_WINDOW_MINUTES} mnt)
                </TrendText>
              )}
            </div>
            {timeseries.data && timeseries.data.series.length > 0 && (
              // Batang lebih tinggi dari teks "Puncak hari ini" di bawahnya, sesuai Figma
              <MiniBars
                values={timeseries.data.series.map((point) => point.occupancy)}
                className="h-16 w-36 shrink-0"
              />
            )}
          </div>

          <p className="text-xs text-muted-foreground">
            {data.peak
              ? `Puncak hari ini ${formatNumber(data.peak.count)} orang · ${formatClock(data.peak.at)}`
              : "Belum ada data puncak hari ini"}
          </p>
        </>
      )}
    </DashboardCard>
  );
}
