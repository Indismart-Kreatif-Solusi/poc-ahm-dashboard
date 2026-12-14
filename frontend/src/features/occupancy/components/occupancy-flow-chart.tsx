"use client";

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { useOccupancyTimeseries } from "@/features/occupancy/hooks/use-occupancy-timeseries";
import type { OccupancyTimeseries, OccupancyTimeseriesPoint } from "@/features/occupancy/types";
import { axisLabel, toHourly, tooltipLabel } from "@/features/occupancy/utils";
import type { Granularity, Period, QueryInput } from "@/lib/api";
import { OCCUPANCY_FLOW_SERIES } from "@/lib/chart-colors";
import { formatClock, formatNumber } from "@/lib/format";

const AXIS_TICK = { fontSize: 10, fill: "var(--muted-foreground)" };

// Granularitas bucket mengikuti periode (kontrak bagian 1), sama seperti chart
// pelanggaran: satu hari per jam, rentang lebih panjang per hari.
const GRANULARITY_BY_PERIOD: Record<Period, Granularity> = {
  live: "hour",
  today: "hour",
  yesterday: "hour",
  last_7_days: "day",
  last_30_days: "day",
  this_month: "day",
  last_month: "day",
  custom: "day",
};

type FlowTooltipProps = {
  active?: boolean;
  label?: string | number;
  granularity: Granularity;
  payload?: { dataKey?: string | number; value?: string | number }[];
};

function FlowTooltip({ active, label, granularity, payload }: FlowTooltipProps) {
  if (!active || !payload?.length) return null;

  return (
    <div className="rounded-lg bg-brand-navy px-3 py-2 text-xs text-white shadow-lg">
      <p className="mb-1 font-semibold">{tooltipLabel(String(label ?? ""), granularity)}</p>
      {payload.map((item) => {
        const series = OCCUPANCY_FLOW_SERIES.find((entry) => entry.key === item.dataKey);
        if (!series) return null;

        return (
          <div key={String(item.dataKey)} className="flex items-center gap-2">
            <span
              className="size-2 rounded-full ring-1 ring-white/70"
              style={{ background: series.color }}
            />
            <span className="text-white/70">{series.label}</span>
            <span className="ml-auto pl-3 font-medium tabular-nums">
              {formatNumber(Number(item.value))}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function FlowChartBody({ data }: { data: OccupancyTimeseries }) {
  const { granularity, now } = data;

  // O3 untuk "hari ini" bisa datang per 15 menit, sedangkan Figma memakai batang
  // per jam. Bucket 15 menit digabung dulu supaya grafiknya tetap terbaca.
  const points: OccupancyTimeseriesPoint[] =
    granularity === "15m" ? toHourly(data.series) : data.series;
  const effective: Granularity = granularity === "15m" ? "hour" : granularity;

  // Bucket yang memuat "sekarang", untuk garis putus-putus penanda waktu.
  const nowBucket = [...points]
    .reverse()
    .find((point) => point.bucket_start <= now)?.bucket_start;

  // Sumbu Y memakai kelipatan bulat (200/500), bukan angka pecahan seperti
  // 65/130/195, supaya mudah dibaca dan sama dengan Figma.
  const peak = points.length
    ? Math.max(...points.map((point) => Math.max(point.in, point.out)))
    : 0;
  const step = peak > 600 ? 500 : peak > 300 ? 200 : 100;
  const yMax = Math.max(step, Math.ceil(peak / step) * step);
  const yTicks = Array.from({ length: yMax / step + 1 }, (_, index) => index * step);

  return (
    <>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {OCCUPANCY_FLOW_SERIES.map((series) => (
          <span key={series.key} className="flex items-center gap-1.5 text-xs">
            <span className="size-2 rounded-sm" style={{ background: series.color }} />
            <span className="text-muted-foreground">{series.legend}</span>
          </span>
        ))}
      </div>

      {/* Tinggi harus eksplisit: `height="100%"` di dalam div bertinggi auto
          (hanya min-h) diukur Recharts sebagai 0, sehingga grafik tampak kosong. */}
      <div className="mt-2 h-[18rem] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={points}
            barGap={2}
            margin={{ top: 18, right: 8, left: 0, bottom: 0 }}
          >
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey="bucket_start"
              tickFormatter={(iso: string) => axisLabel(iso, effective)}
              tickLine={false}
              axisLine={false}
              tick={AXIS_TICK}
              minTickGap={12}
            />
            <YAxis
              allowDecimals={false}
              domain={[0, yMax]}
              ticks={yTicks}
              tickFormatter={formatNumber}
              tickLine={false}
              axisLine={false}
              tick={AXIS_TICK}
              width={40}
            />
            <Tooltip
              content={<FlowTooltip granularity={effective} />}
              cursor={{ fill: "var(--muted)", opacity: 0.5 }}
            />

            {nowBucket && (
              <ReferenceLine
                x={nowBucket}
                stroke="var(--brand-lavender)"
                strokeDasharray="3 3"
                label={{
                  value: `Sekarang ${formatClock(now)}`,
                  position: "top",
                  fontSize: 10,
                  fill: "var(--muted-foreground)",
                }}
              />
            )}

            {OCCUPANCY_FLOW_SERIES.map((series) => (
              <Bar
                key={series.key}
                dataKey={series.key}
                name={series.label}
                fill={series.color}
                maxBarSize={9}
                radius={[3, 3, 0, 0]}
              />
            ))}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </>
  );
}

type OccupancyFlowChartProps = {
  params: QueryInput;
  period: Period;
  onPeriodChange: (period: Period) => void;
};

/** Chart "Arus Masuk & Keluar" dari O3 `GET /occupancy/timeseries`. */
export function OccupancyFlowChart({ params, period, onPeriodChange }: OccupancyFlowChartProps) {
  const { data, isError, error } = useOccupancyTimeseries({
    ...params,
    period,
    granularity: GRANULARITY_BY_PERIOD[period],
  });

  const periodSelect = (
    <PeriodSelect
      value={period}
      onChange={onPeriodChange}
      label="Pilih periode arus masuk dan keluar"
    />
  );

  return (
    <DashboardCard
      title="Arus Masuk & Keluar"
      meta="(granularitas mengikuti periode)"
      action={periodSelect}
      fillHeight
    >
      {isError && (
        <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>
      )}
      {!data && !isError && <Skeleton className="h-64 w-full" />}
      {data && <FlowChartBody data={data} />}
    </DashboardCard>
  );
}
