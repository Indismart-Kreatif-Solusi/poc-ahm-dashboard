"use client";

import { TrendingUp } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { useCardExpand } from "@/components/shared/expandable-card";
import { Skeleton } from "@/components/ui/skeleton";
import { useOccupancyPrediction } from "@/features/prediction/hooks/use-occupancy-prediction";
import type { OccupancyPrediction, PredictionPoint } from "@/features/prediction/types";
import { hourTick, toMinutes } from "@/features/prediction/utils";
import { PREDICTION_SERIES } from "@/lib/chart-colors";
import { formatNumber } from "@/lib/format";

const AXIS_TICK = { fontSize: 10, fill: "var(--muted-foreground)" };

type ChartPoint = PredictionPoint & { minutes: number };

type PredictionTooltipProps = {
  active?: boolean;
  payload?: {
    value?: string | number | null;
    dataKey?: string | number;
    payload?: ChartPoint;
  }[];
};

function PredictionTooltip({ active, payload }: PredictionTooltipProps) {
  const rows = payload?.filter((item) => item.value !== null && item.value !== undefined);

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

function PredictionChartBody({ data }: { data: OccupancyPrediction }) {
  const { expanded } = useCardExpand();  
  const rows: ChartPoint[] = data.points.map((point) => ({
    ...point,
    minutes: toMinutes(point.time),
  }));

  const start = rows[0]?.minutes ?? 0;
  const end = rows[rows.length - 1]?.minutes ?? 0;
  const nowMinutes = toMinutes(data.now.time);
  const peakMinutes = toMinutes(data.peakTime);
  const peakPercent = Math.round((data.peakCount / data.capacity) * 100);

  // Sumbu Y: kelipatan 1.000 di atas kapasitas
  const yMax = Math.ceil((data.capacity * 1.1) / 1000) * 1000;
  const yTicks = Array.from({ length: yMax / 1000 + 1 }, (_, index) => index * 1000);

  // Sumbu X: label tiap 3 jam, mulai dari kelipatan 3 pertama
  const xTicks: number[] = [];
  for (let hour = Math.ceil(start / 180) * 3; hour * 60 <= end; hour += 3) {
    xTicks.push(hour * 60);
  }

  return (
    <>
      <p className="text-sm font-semibold text-brand-ungu">
        Puncak diperkirakan {data.peakTime} · {formatNumber(data.peakCount)} orang ({peakPercent}%
        kapasitas)
      </p>

        <div className={expanded ? "min-h-0 flex-1" : "h-56 sm:h-[13.5rem]"}>
            
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 22, right: 14, left: 0, bottom: 0 }}>
            {/* Pita prediksi: dari "Sekarang" sampai ujung grafik */}
            <ReferenceArea
              x1={nowMinutes}
              x2={end}
              fill="var(--brand-mint)"
              fillOpacity={0.5}
              strokeOpacity={0}
            />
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
              y={data.capacity}
              stroke="var(--status-danger)"
              strokeDasharray="4 3"
              label={{
                value: `Kapasitas ${formatNumber(data.capacity)}`,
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
              strokeWidth={expanded ? 3 : 2}
              fill={PREDICTION_SERIES.actual.color}
              fillOpacity={0.1}
              dot={false}
              activeDot={{ r: 3 }}
            />
            <Line
              dataKey="predicted"
              type="monotone"
              stroke={PREDICTION_SERIES.predicted.color}
              strokeWidth={expanded ? 3 : 2}
              strokeDasharray="5 4"
              dot={false}
              activeDot={{ r: 3 }}
            />

            <ReferenceDot
              x={nowMinutes}
              y={data.now.count}
              r={expanded ? 6 : 4}
              fill="var(--brand-ungu)"
              stroke="var(--card)"
              strokeWidth={2}
              label={
                <PointLabel text={`Sekarang ${formatNumber(data.now.count)}`} anchor="end" />
              }
            />
            <ReferenceDot
              x={peakMinutes}
              y={data.peakCount}
              r={expanded ? 6 : 4}
              fill="var(--brand-teal)"
              stroke="var(--card)"
              strokeWidth={2}
              label={
                <PointLabel
                  text={`${data.peakTime} · ${formatNumber(data.peakCount)}`}
                  anchor="middle"
                />
              }
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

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
  const { data, isError, error } = useOccupancyPrediction();

  const meta = data ? `(akurasi 7 hari ${data.accuracy}%)` : undefined;

  return (
    <DashboardCard title="Prediksi Okupansi" icon={TrendingUp} meta={meta} className="h-full">
      {isError && <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>}
      {!data && !isError && <Skeleton className="h-64 w-full" />}
      {data && <PredictionChartBody data={data} />}
    </DashboardCard>
  );
}