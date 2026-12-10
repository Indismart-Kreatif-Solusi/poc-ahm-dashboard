"use client";

import { TrendingUp } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import { useDashboardParams } from "@/features/dashboard/hooks/use-dashboard-params";
import { usePredictionsSummary } from "@/features/prediction/hooks/use-predictions-summary";
import { usePredictionsTimeseries } from "@/features/prediction/hooks/use-predictions-timeseries";
import type { PredictionsSummary, PredictionsTimeseries } from "@/features/prediction/types";
import { hourTick, toMinutes } from "@/features/prediction/utils";
import type { Period } from "@/lib/api";
import { PREDICTION_SERIES } from "@/lib/chart-colors";
import { formatClock, formatNumber } from "@/lib/format";

const AXIS_TICK = { fontSize: 10, fill: "var(--muted-foreground)" };

// Prediksi selalu untuk hari berjalan; header tidak punya dropdown (Figma).
const PERIOD: Period = "today";

type ChartPoint = {
  bucket_start: string;
  time: string;
  minutes: number;
  actual: number | null;
  predicted: number | null;
  lower: number | null;
  upper: number | null;
};

type PredictionTooltipProps = {
  active?: boolean;
  payload?: {
    value?: string | number | null;
    dataKey?: string | number;
    payload?: ChartPoint;
  }[];
};

function PredictionTooltip({ active, payload }: PredictionTooltipProps) {
  const rows = payload?.filter(
    (item) => item.value !== null && item.value !== undefined && item.dataKey !== "upper",
  );

  if (!active || !rows?.length) return null;

  return (
    <div className="rounded-lg bg-brand-navy px-3 py-2 text-xs text-white shadow-lg">
      <p className="mb-1 font-semibold">{rows[0].payload?.time}</p>
      {rows.map((item) => {
        const series = PREDICTION_SERIES[item.dataKey as keyof typeof PREDICTION_SERIES];

        if (!series) return null;

        return (
          <div key={item.dataKey} className="flex items-center gap-2">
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

type PointLabelProps = {
  viewBox?: { x?: number; y?: number; width?: number };
  text: string;
  anchor: "start" | "middle" | "end";
};

// Label di atas titik: "Sekarang" rata kanan (ke kiri titik), puncak rata kiri (ke kanan titik)
function PointLabel({ viewBox, text, anchor }: PointLabelProps) {
  if (viewBox?.x === undefined || viewBox.y === undefined) return null;

  const centerX = viewBox.x + (viewBox.width ?? 0) / 2;
  const x = anchor === "end" ? centerX - 4 : anchor === "middle" ? centerX : centerX + 6;
  return (
    <text
      x={x}
      y={viewBox.y - 8}
      textAnchor={anchor}
      fontSize={11}
      fontWeight={600}
      fill="var(--brand-navy)"
    >
      {text}
    </text>
  );
}

type PredictionChartBodyProps = {
  timeseries: PredictionsTimeseries;
  summary: PredictionsSummary;
};

function PredictionChartBody({ timeseries, summary }: PredictionChartBodyProps) {
  const rows: ChartPoint[] = timeseries.series.map((point) => {
    const time = formatClock(point.bucket_start);

    return { ...point, time, minutes: toMinutes(time) };
  });

  const start = rows[0]?.minutes ?? 0;
  const end = rows[rows.length - 1]?.minutes ?? 0;
  const nowMinutes = toMinutes(formatClock(timeseries.now.at));
  // P1 boleh mengirim `predicted_peak: null` (model belum punya cukup data).
  const peak = summary.predicted_peak;
  const peakMinutes = peak ? toMinutes(formatClock(peak.at)) : null;

  // Sumbu Y: kelipatan 1.000 di atas kapasitas
  const yMax = Math.ceil((timeseries.capacity * 1.1) / 1000) * 1000;
  const yTicks = Array.from({ length: yMax / 1000 + 1 }, (_, index) => index * 1000);

  // Sumbu X: label tiap 3 jam, mulai dari kelipatan 3 pertama
  const xTicks: number[] = [];
  for (let hour = Math.ceil(start / 180) * 3; hour * 60 <= end; hour += 3) {
    xTicks.push(hour * 60);
  }

  return (
    <>
      <p className="text-sm font-semibold text-brand-ungu">
        {peak
          ? `Puncak diperkirakan ${formatClock(peak.at)} · ${formatNumber(peak.count)} orang${
              peak.utilization_pct === null ? "" : ` (${peak.utilization_pct}% kapasitas)`
            }`
          : "Belum ada prediksi puncak untuk periode ini"}
      </p>

      {/* min-h + flex-1: grafik ikut memanjang mengisi kartu, jadi tidak ada
          ruang putih sisa di bawah saat kartu sebelahnya lebih tinggi */}
      <div className="min-h-[13.5rem] flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 22, right: 14, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey="minutes"
              type="number"
              domain={[start, end]}
              ticks={xTicks}
              tickFormatter={hourTick}
              tickLine={false}
              axisLine={false}
              tick={AXIS_TICK}
            />
            <YAxis
              domain={[0, yMax]}
              ticks={yTicks}
              tickFormatter={formatNumber}
              tickLine={false}
              axisLine={false}
              tick={AXIS_TICK}
              width={44}
            />
            <ReferenceLine
              y={timeseries.capacity}
              stroke="var(--status-danger)"
              strokeDasharray="4 3"
              label={{
                value: `Kapasitas ${formatNumber(timeseries.capacity)}`,
                position: "insideTopLeft",
                fontSize: 10,
                fill: "var(--status-danger)",
              }}
            />
            <ReferenceLine
              x={nowMinutes}
              stroke="var(--brand-lavender)"
              strokeDasharray="3 3"
            />
            <Tooltip content={<PredictionTooltip />} cursor={{ stroke: "var(--border)" }} />

            <Area
              dataKey="actual"
              type="monotone"
              stroke={PREDICTION_SERIES.actual.color}
              strokeWidth={2}
              fill={PREDICTION_SERIES.actual.color}
              fillOpacity={0.1}
              dot={false}
              activeDot={{ r: 3 }}
            />
            <Line
              dataKey="predicted"
              type="monotone"
              stroke={PREDICTION_SERIES.predicted.color}
              strokeWidth={2}
              strokeDasharray="5 4"
              dot={false}
              activeDot={{ r: 3 }}
            />

            <ReferenceDot
              x={nowMinutes}
              y={timeseries.now.actual}
              r={4}
              fill="var(--brand-ungu)"
              stroke="var(--card)"
              strokeWidth={2}
              label={
                <PointLabel text={`Sekarang ${formatNumber(timeseries.now.actual)}`} anchor="end" />
              }
            />
            {peak && peakMinutes !== null && (
              <ReferenceDot
                x={peakMinutes}
                y={peak.count}
                r={4}
                fill="var(--brand-teal)"
                stroke="var(--card)"
                strokeWidth={2}
                label={
                  <PointLabel
                    text={`${formatClock(peak.at)} · ${formatNumber(peak.count)}`}
                    anchor="middle"
                  />
                }
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Legend sesuai Figma: hanya dua seri, tanpa rentang prediksi/kapasitas */}
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {Object.values(PREDICTION_SERIES).map((series) => (
          <span key={series.label} className="flex items-center gap-1.5 text-xs">
            <span className="size-2 rounded-sm" style={{ background: series.color }} />
            <span className="text-muted-foreground">{series.label}</span>
          </span>
        ))}
      </div>
    </>
  );
}

export function OccupancyPredictionCard() {
  const params = useDashboardParams();
  const summary = usePredictionsSummary({ ...params, period: PERIOD });
  const timeseries = usePredictionsTimeseries({ ...params, period: PERIOD });

  const isError = summary.isError || timeseries.isError;
  const error = summary.error ?? timeseries.error;

  // Header Figma: "(akurasi 7 hari 93%)". Angka ini opsional dari backend —
  // selama belum dikirim, cukup tampilkan periode agar tidak mengarang angka.
  const accuracy = summary.data?.accuracy_pct;
  const accuracyDays = summary.data?.accuracy_window_days ?? 7;
  const meta =
    accuracy === null || accuracy === undefined
      ? "(hari ini)"
      : `(akurasi ${accuracyDays} hari ${accuracy}%)`;

  return (
    <DashboardCard
      title="Prediksi Okupansi"
      icon={TrendingUp}
      meta={meta}
      className="h-full"
      fillHeight
    >
      {isError && <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>}
      {!isError && !(summary.data && timeseries.data) && <Skeleton className="h-64 w-full" />}
      {summary.data && timeseries.data && (
        <PredictionChartBody timeseries={timeseries.data} summary={summary.data} />
      )}
    </DashboardCard>
  );
}
