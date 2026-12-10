"use client";

import { ChartColumn } from "lucide-react";
import { useState } from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  LabelList,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { useDashboardParams } from "@/features/dashboard/hooks/use-dashboard-params";
import { useViolationsTimeseries } from "@/features/violations/hooks/use-violations-timeseries";
import type { ViolationsTimeseries } from "@/features/violations/types";
import {
  bucketLabel,
  formatTopZones,
  isMidnight,
  isNightShift,
  peakOf,
  tickLabel,
  totalOf,
} from "@/features/violations/utils";
import type { Granularity, Period } from "@/lib/api";
import { VIOLATION_SERIES } from "@/lib/chart-colors";

const AXIS_TICK = { fontSize: 10, fill: "var(--muted-foreground)" };

// Periode default chart, sesuai Figma ("Hari ini").
const DEFAULT_PERIOD: Period = "today";

// Granularitas bucket mengikuti periode (kontrak bagian 1): satu hari per jam,
// rentang lebih panjang per hari.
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

type ChartTooltipProps = {
  active?: boolean;
  label?: string | number;
  granularity: Granularity;
  payload?: {
    name?: string | number;
    value?: string | number;
    color?: string;
    dataKey?: string | number;
  }[];
};

function ChartTooltip({ active, label, granularity, payload }: ChartTooltipProps) {
  const rows = payload?.filter((item) => item.dataKey !== "peak");

  if (!active || !rows?.length) return null;

  return (
    <div className="rounded-lg bg-brand-navy px-3 py-2 text-xs text-white shadow-lg">
      <p className="mb-1 font-semibold">{bucketLabel(String(label ?? ""), granularity)}</p>
      {rows.map((item) => (
        <div key={item.dataKey} className="flex items-center gap-2">
          <span
            className="size-2 rounded-full ring-1 ring-white/70"
            style={{ background: item.color }}
          />
          <span className="text-white/70">{item.name}</span>
          <span className="ml-auto pl-3 font-medium">{item.value}</span>
        </div>
      ))}
    </div>
  );
}

function ViolationsChartBody({ data }: { data: ViolationsTimeseries }) {
  const { series, summary, granularity } = data;
  const hourly = granularity === "hour";

  // "total" dipakai untuk angka di atas group, "peak" untuk posisi angka itu
  const rows = series.map((bucket) => ({
    ...bucket,
    total: totalOf(bucket),
    peak: peakOf(bucket),
  }));

  // Penanda shift malam berasal dari backend (`bucket.shift`). Bila backend
  // belum mengonfigurasi jadwalnya, daftar ini kosong dan blok hijau tidak
  // digambar - frontend tidak lagi menebak jamnya sendiri.
  const nightRows = hourly ? series.filter(isNightShift) : [];
  const nightStart = nightRows[0]?.bucket_start;
  const nightEnd = nightRows[nightRows.length - 1]?.bucket_start;
  const midnight = hourly
    ? series.find((bucket) => isMidnight(bucket.bucket_start))?.bucket_start
    : undefined;
  const currentBucket = series[series.length - 1]?.bucket_start; // bucket terakhir = periode berjalan

  return (
    <>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {VIOLATION_SERIES.map((seriesItem) => (
          <span key={seriesItem.key} className="flex items-center gap-1.5 text-xs">
            <span className="size-2 rounded-sm" style={{ background: seriesItem.color }} />
            <span className="text-muted-foreground">
              {seriesItem.label} (
              {series.reduce((sum, bucket) => sum + (bucket.by_type[seriesItem.key] ?? 0), 0)})
            </span>
          </span>
        ))}
      </div>

      {/* Grafik: tinggi tetap, mengisi sisa tinggi kartu supaya tidak ada ruang kosong */}
      <div className="min-h-[13.5rem] w-full flex-1">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={rows}
              barCategoryGap="18%"
              barGap={2}
              margin={{ top: 18, right: 4, left: 0, bottom: 0 }}
            >
              {nightStart && nightEnd && (
                <ReferenceArea
                  x1={nightStart}
                  x2={nightEnd}
                  fill="var(--brand-mint)"
                  fillOpacity={0.5}
                  strokeOpacity={0}
                  label={{
                    value: "Shift malam",
                    position: "insideTopLeft",
                    fontSize: 10,
                    fill: "var(--muted-foreground)",
                  }}
                />
              )}
              {currentBucket && (
                <ReferenceArea
                  x1={currentBucket}
                  x2={currentBucket}
                  fill="none"
                  stroke="var(--brand-lavender)"
                  strokeDasharray="3 3"
                />
              )}
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
              {midnight && (
                <ReferenceLine
                  x={midnight}
                  className="hide-label-mobile"
                  stroke="var(--brand-lavender)"
                  strokeDasharray="3 3"
                  label={{
                    value: "Hari ini",
                    position: "insideBottomRight",
                    fontSize: 10,
                    fill: "var(--muted-foreground)",
                  }}
                />
              )}
              {/* Tanpa interval={0}: label yang tidak muat dilewati otomatis */}
              <XAxis
                dataKey="bucket_start"
                tickFormatter={(iso: string) => tickLabel(iso, granularity)}
                tickLine={false}
                axisLine={false}
                tick={AXIS_TICK}
                minTickGap={14}
              />
              <YAxis
                allowDecimals={false}
                domain={[0, "dataMax + 1"]}
                tickLine={false}
                axisLine={false}
                tick={AXIS_TICK}
                width={24}
              />
              <Tooltip
                content={<ChartTooltip granularity={granularity} />}
                cursor={{ fill: "var(--muted)", opacity: 0.5 }}
              />

              {VIOLATION_SERIES.map((seriesItem) => (
                <Bar
                  key={seriesItem.key}
                  dataKey={`by_type.${seriesItem.key}`}
                  name={seriesItem.label}
                  fill={seriesItem.color}
                  maxBarSize={11}
                  radius={[3, 3, 0, 0]}
                />
              ))}

              {/* Garis tak terlihat, hanya untuk menempelkan angka total di atas tiap group */}
              <Line
                dataKey="peak"
                stroke="none"
                dot={false}
                activeDot={false}
                tooltipType="none"
                legendType="none"
              >
                <LabelList
                  dataKey="total"
                  position="top"
                  fontSize={11}
                  fontWeight={600}
                  fill="var(--brand-navy)"
                  formatter={(value: unknown) => (Number(value) > 0 ? Number(value) : "")}
                />
              </Line>
            </ComposedChart>
          </ResponsiveContainer>
      </div>

      <p className="text-xs text-muted-foreground">
        24 jam terakhir:{" "}
        <span className="font-medium text-foreground">{summary.last_24h_total} pelanggaran</span>{" "}
        (hari ini {summary.period_total}) · Puncak{" "}
        <span className="font-medium text-foreground">
          {summary.peak
            ? `${bucketLabel(summary.peak.bucket_start, granularity)} (${summary.peak.count})`
            : "—"}
        </span>
        {summary.top_zones.length > 0 && (
          <> · Terbanyak: {formatTopZones(summary.top_zones)}</>
        )}
      </p>
    </>
  );
}

export function ViolationsHourlyChart() {
  const [period, setPeriod] = useState<Period>(DEFAULT_PERIOD);
  const params = useDashboardParams();
  const { data, isError, error } = useViolationsTimeseries({
    ...params,
    period,
    granularity: GRANULARITY_BY_PERIOD[period],
  });

  const periodSelect = (
    <PeriodSelect value={period} onChange={setPeriod} label="Pilih periode pelanggaran" />
  );

  return (
    <DashboardCard
      title="Pelanggaran per Jam — Jenis"
      icon={ChartColumn}
      meta="(granularitas mengikuti periode)"
      action={periodSelect}
      className="h-full"
      fillHeight
    >
      {isError && <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>}
      {!data && !isError && <Skeleton className="h-64 w-full" />}
      {data && <ViolationsChartBody data={data} />}
    </DashboardCard>
  );
}
