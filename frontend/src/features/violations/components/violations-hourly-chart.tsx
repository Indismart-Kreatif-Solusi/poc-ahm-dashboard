"use client";

import { ChartColumn } from "lucide-react";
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
import { useCardExpand } from "@/components/shared/expandable-card";
import { Skeleton } from "@/components/ui/skeleton";
import { useViolationsHourly } from "@/features/violations/hooks/use-violations-hourly";
import type { ViolationHourly } from "@/features/violations/types";
import {
  formatHour,
  hourLabel,
  isMidnight,
  isNightHour,
  peakOf,
  summarizeViolations,
  totalOf,
} from "@/features/violations/utils";
import { VIOLATION_SERIES } from "@/lib/chart-colors";
import { cn } from "@/lib/utils";

const AXIS_TICK = { fontSize: 10, fill: "var(--muted-foreground)" };

type ChartTooltipProps = {
  active?: boolean;
  label?: string | number;
  payload?: {
    name?: string | number;
    value?: string | number;
    color?: string;
    dataKey?: string | number;
  }[];
};

function ChartTooltip({ active, label, payload }: ChartTooltipProps) {
  const rows = payload?.filter((item) => item.dataKey !== "peak");

  if (!active || !rows?.length) return null;

  return (
    <div className="rounded-lg bg-brand-navy px-3 py-2 text-xs text-white shadow-lg">
      <p className="mb-1 font-semibold">{formatHour(String(label ?? ""))}</p>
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

function ViolationsChartBody({ data }: { data: ViolationHourly[] }) {
  const { expanded } = useCardExpand();

  // "total" dipakai untuk angka di atas group, "peak" untuk posisi angka itu
  const rows = data.map((row) => ({ ...row, total: totalOf(row), peak: peakOf(row) }));

  const nightRows = data.filter((row) => isNightHour(row.hour));
  const nightStart = nightRows[0]?.hour;
  const nightEnd = nightRows[nightRows.length - 1]?.hour;
  const midnight = data.find((row) => isMidnight(row.hour))?.hour;
  const currentHour = data[data.length - 1]?.hour; // jam terakhir = jam yang sedang berjalan

  const summary = summarizeViolations(data);

  return (
    <>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {VIOLATION_SERIES.map((series) => (
          <span key={series.key} className="flex items-center gap-1.5 text-xs">
            <span className="size-2 rounded-sm" style={{ background: series.color }} />
            <span className="text-muted-foreground">
              {series.label} ({data.reduce((sum, row) => sum + row[series.key], 0)})
            </span>
          </span>
        ))}
      </div>

      {/* Layar sempit: grafik punya lebar minimum dan bisa digeser ke samping, supaya batang dan label tetap terbaca */}
           <div className={cn(expanded && "flex min-h-0 flex-1")}>
        <div className={cn("w-full", expanded ? "min-h-64" : "h-56 sm:h-[13.5rem]")}>
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={rows}
              barCategoryGap="15%"
              barGap={1}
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
              {currentHour && (
                <ReferenceArea
                  x1={currentHour}
                  x2={currentHour}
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
                dataKey="hour"
                tickFormatter={hourLabel}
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
                content={<ChartTooltip />}
                cursor={{ fill: "var(--muted)", opacity: 0.5 }}
              />

              {VIOLATION_SERIES.map((series) => (
                <Bar
                  key={series.key}
                  dataKey={series.key}
                  name={series.label}
                  fill={series.color}
                  maxBarSize={expanded ? 20 : 8}
                  radius={expanded ? [4, 4, 0, 0] : [2, 2, 0, 0]}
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
      </div>

      <p className="text-xs text-muted-foreground">
        {data.length} jam terakhir:{" "}
        <span className="font-medium text-foreground">{summary.total} pelanggaran</span> (hari ini{" "}
        {summary.today}) · Puncak{" "}
        <span className="font-medium text-foreground">
          {formatHour(summary.peakHour)} ({summary.peakTotal})
        </span>
      </p>
    </>
  );
}

export function ViolationsHourlyChart() {
  const { data, isError, error } = useViolationsHourly();

  const first = data?.[0];
  const last = data?.[data.length - 1];
  const meta =
    data && first && last
      ? `(${data.length} jam terakhir · ${formatHour(first.hour)}–${formatHour(last.hour)})`
      : undefined;

  return (
    <DashboardCard
      title="Pelanggaran per Jam — Jenis"
      icon={ChartColumn}
      meta={meta}
      className="h-full"
    >
      {isError && <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>}
      {!data && !isError && <Skeleton className="h-64 w-full" />}
      {data && <ViolationsChartBody data={data} />}
    </DashboardCard>
  );
}