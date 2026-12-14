"use client";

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
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { usePredictionsSummary } from "@/features/prediction/hooks/use-predictions-summary";
import { usePredictionsTimeseries } from "@/features/prediction/hooks/use-predictions-timeseries";
import type { PredictionsSummary, PredictionsTimeseries } from "@/features/prediction/types";
import { hourTick, toMinutes } from "@/features/prediction/utils";
import type { Period, QueryInput } from "@/lib/api";
import { PREDICTION_SERIES } from "@/lib/chart-colors";
import { formatClock, formatNumber } from "@/lib/format";

const AXIS_TICK = { fontSize: 10, fill: "var(--muted-foreground)" };

// Warna rentang prediksi & garis kapasitas; disimpan di sini karena hanya
// dipakai chart ini (bukan seri data seperti PREDICTION_SERIES).
const BAND_COLOR = "var(--brand-mint)";
const CAPACITY_COLOR = "var(--status-danger)";

type ChartPoint = {
  bucket_start: string;
  time: string;
  minutes: number;
  actual: number | null;
  predicted: number | null;
  lower: number | null;
  upper: number | null;
  /** Dasar tumpukan area rentang (lower). */
  bandBase: number | null;
  /** Tinggi rentang (upper - lower). */
  bandHeight: number | null;
};

type PredictionTooltipProps = {
  active?: boolean;
  payload?: { dataKey?: string | number; payload?: ChartPoint }[];
  bandPct: number;
};

function PredictionTooltip({ active, payload, bandPct }: PredictionTooltipProps) {
  const point = payload?.[0]?.payload;

  if (!active || !point) return null;

  const rows = [
    point.actual !== null && {
      label: PREDICTION_SERIES.actual.label,
      value: formatNumber(point.actual),
      color: PREDICTION_SERIES.actual.color,
    },
    point.predicted !== null && {
      label: PREDICTION_SERIES.predicted.label,
      value: formatNumber(point.predicted),
      color: PREDICTION_SERIES.predicted.color,
    },
    point.lower !== null &&
      point.upper !== null && {
        label: `Rentang ±${bandPct}%`,
        value: `${formatNumber(point.lower)} – ${formatNumber(point.upper)}`,
        color: BAND_COLOR,
      },
  ].filter(Boolean) as { label: string; value: string; color: string }[];

  if (rows.length === 0) return null;

  return (
    <div className="rounded-lg bg-brand-navy px-3 py-2 text-xs text-white shadow-lg">
      <p className="mb-1 font-semibold">{point.time}</p>
      {rows.map((row) => (
        <div key={row.label} className="flex items-center gap-2">
          <span
            className="size-2 rounded-full ring-1 ring-white/70"
            style={{ background: row.color }}
          />
          <span className="text-white/70">{row.label}</span>
          <span className="ml-auto pl-3 font-medium tabular-nums">{row.value}</span>
        </div>
      ))}
    </div>
  );
}

type PointLabelProps = {
  viewBox?: { x?: number; y?: number; width?: number };
  text: string;
  /** `end` = kotak di kiri titik (label "Sekarang"), `start` = di kanan titik (label puncak). */
  anchor: "start" | "end";
};

// Label di atas titik memakai kotak navy seperti Figma, supaya terbaca di atas
// garis chart. Lebar kotak diperkirakan dari panjang teks (font 10 px).
function PointLabel({ viewBox, text, anchor }: PointLabelProps) {
  if (viewBox?.x === undefined || viewBox.y === undefined) return null;

  const centerX = viewBox.x + (viewBox.width ?? 0) / 2;
  const width = text.length * 5.4 + 12;
  const boxX = anchor === "end" ? centerX - 8 - width : centerX + 8;

  return (
    <g>
      <rect
        x={boxX}
        y={viewBox.y - 22}
        width={width}
        height={17}
        rx={4}
        fill="var(--brand-navy)"
      />
      <text
        x={boxX + 6}
        y={viewBox.y - 10}
        fontSize={10}
        fontWeight={500}
        fill="var(--card)"
      >
        {text}
      </text>
    </g>
  );
}

function ChartBody({
  timeseries,
  summary,
  bandPct,
}: {
  timeseries: PredictionsTimeseries;
  summary: PredictionsSummary;
  bandPct: number;
}) {
  const rows: ChartPoint[] = timeseries.series.map((point) => {
    const time = formatClock(point.bucket_start);

    return {
      ...point,
      time,
      minutes: toMinutes(time),
      bandBase: point.lower,
      bandHeight:
        point.lower !== null && point.upper !== null ? point.upper - point.lower : null,
    };
  });

  const start = rows[0]?.minutes ?? 0;
  const end = rows[rows.length - 1]?.minutes ?? 0;
  const nowMinutes = toMinutes(formatClock(timeseries.now.at));
  // P1 boleh mengirim `predicted_peak: null`; grafik tetap tampil tanpa anotasi puncak.
  const peak = summary.predicted_peak;
  const peakMinutes = peak ? toMinutes(formatClock(peak.at)) : null;

  // Sumbu Y kelipatan 500, dengan ruang kecil di atas nilai tertinggi
  // (kapasitas atau puncak prediksi). Untuk data Figma ini berakhir di 2.000.
  const ceiling = Math.max(timeseries.capacity, peak?.count ?? 0);
  const yMax = Math.ceil((ceiling * 1.05) / 500) * 500;
  const yTicks = Array.from({ length: yMax / 500 + 1 }, (_, index) => index * 500);

  // Sumbu X: label tiap jam dalam format "06:00", sama seperti Figma.
  const xTicks: number[] = [];
  for (let hour = Math.ceil(start / 60); hour * 60 <= end; hour += 1) {
    xTicks.push(hour * 60);
  }

  const legend = [
    { label: PREDICTION_SERIES.actual.label, color: PREDICTION_SERIES.actual.color, dashed: false },
    {
      label: PREDICTION_SERIES.predicted.label,
      color: PREDICTION_SERIES.predicted.color,
      dashed: true,
    },
    { label: `Rentang prediksi ±${bandPct}%`, color: BAND_COLOR, dashed: false },
    { label: "Kapasitas total", color: CAPACITY_COLOR, dashed: true },
  ];

  return (
    <>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {legend.map((item) => (
          <span key={item.label} className="flex items-center gap-1.5 text-xs">
            <span
              className="h-0.5 w-4 rounded-full"
              style={{
                background: item.color,
                // Garis putus-putus untuk seri yang di chart juga putus-putus.
                backgroundImage: item.dashed
                  ? `repeating-linear-gradient(to right, ${item.color} 0 3px, transparent 3px 5px)`
                  : undefined,
              }}
            />
            <span className="text-muted-foreground">{item.label}</span>
          </span>
        ))}
      </div>

      {/* Tinggi harus eksplisit: `height="100%"` di induk bertinggi auto
          diukur Recharts sebagai 0 dan grafiknya tidak tergambar. */}
      <div className="mt-2 h-[20rem] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 26, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey="minutes"
              type="number"
              domain={[start, end]}
              ticks={xTicks}
              tickFormatter={(minutes: number) => `${hourTick(minutes)}:00`}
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
              stroke={CAPACITY_COLOR}
              strokeDasharray="4 3"
              label={{
                value: `Kapasitas ${formatNumber(timeseries.capacity)}`,
                position: "insideTopRight",
                fontSize: 10,
                fill: CAPACITY_COLOR,
              }}
            />
            <ReferenceLine
              x={nowMinutes}
              stroke="var(--brand-lavender)"
              strokeDasharray="3 3"
            />

            <Tooltip content={<PredictionTooltip bandPct={bandPct} />} cursor={{ stroke: "var(--border)" }} />

            {/* Rentang prediksi: dua area bertumpuk (lower sebagai dasar,
                selisih upper-lower sebagai tinggi) membentuk pita. */}
            <Area
              dataKey="bandBase"
              stackId="band"
              stroke="none"
              fill="transparent"
              isAnimationActive={false}
              activeDot={false}
            />
            <Area
              dataKey="bandHeight"
              stackId="band"
              stroke="none"
              fill={BAND_COLOR}
              fillOpacity={0.55}
              isAnimationActive={false}
              activeDot={false}
            />

            <Line
              dataKey="actual"
              type="monotone"
              stroke={PREDICTION_SERIES.actual.color}
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 3 }}
              isAnimationActive={false}
            />
            <Line
              dataKey="predicted"
              type="monotone"
              stroke={PREDICTION_SERIES.predicted.color}
              strokeWidth={2}
              strokeDasharray="5 4"
              dot={false}
              activeDot={{ r: 3 }}
              isAnimationActive={false}
            />

            <ReferenceDot
              x={nowMinutes}
              y={timeseries.now.actual}
              r={4}
              fill={PREDICTION_SERIES.actual.color}
              stroke="var(--card)"
              strokeWidth={2}
              label={
                <PointLabel
                  text={`Sekarang ${formatClock(timeseries.now.at)} · ${formatNumber(timeseries.now.actual)}`}
                  anchor="end"
                />
              }
            />
            {peak && peakMinutes !== null && (
              <ReferenceDot
                x={peakMinutes}
                y={peak.count}
                r={4}
                fill={PREDICTION_SERIES.predicted.color}
                stroke="var(--card)"
                strokeWidth={2}
                label={
                  <PointLabel
                    text={`Prediksi puncak ${formatClock(peak.at)} · ${formatNumber(peak.count)}${
                      peak.utilization_pct === null ? "" : ` (${peak.utilization_pct}%)`
                    }`}
                    anchor="start"
                  />
                }
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </>
  );
}

type PredictionVsActualChartProps = {
  params: QueryInput;
  period: Period;
  onPeriodChange: (period: Period) => void;
};

/** Chart "Okupansi Aktual vs Prediksi" dari P1 + P2. */
export function PredictionVsActualChart({
  params,
  period,
  onPeriodChange,
}: PredictionVsActualChartProps) {
  const summary = usePredictionsSummary({ ...params, period });
  const timeseries = usePredictionsTimeseries({ ...params, period });

  const isError = summary.isError || timeseries.isError;
  const error = summary.error ?? timeseries.error;

  const periodSelect = (
    <PeriodSelect value={period} onChange={onPeriodChange} label="Pilih periode prediksi" />
  );

  return (
    <DashboardCard title="Okupansi Aktual vs Prediksi" action={periodSelect}>
      {isError && (
        <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>
      )}
      {!isError && !(summary.data && timeseries.data) && <Skeleton className="h-64 w-full" />}
      {summary.data && timeseries.data && (
        <ChartBody
          timeseries={timeseries.data}
          summary={summary.data}
          bandPct={timeseries.data.band_pct}
        />
      )}
    </DashboardCard>
  );
}
