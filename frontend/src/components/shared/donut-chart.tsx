"use client";

import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import { useCardExpand } from "@/components/shared/expandable-card";
import { formatNumber, formatPercent } from "@/lib/format";
import { cn } from "@/lib/utils";

export type DonutItem = {
  key: string;
  label: string;
  value: number;
  percent: number;
  color: string;
};

type DonutTooltipProps = {
  active?: boolean;
  payload?: { payload: DonutItem }[];
  unit: string;
};

function DonutTooltip({ active, payload, unit }: DonutTooltipProps) {
  const item = payload?.[0]?.payload;

  if (!active || !item) return null;

  return (
    <div className="rounded-lg bg-brand-navy px-3 py-2 text-xs text-white shadow-lg">
      <div className="flex items-center gap-2">
        <span
          className="size-2.5 rounded-full ring-1 ring-white/70"
          style={{ background: item.color }}
        />
        <span className="font-semibold">{item.label}</span>
      </div>
      <p className="mt-1 text-white/70">
        {formatNumber(item.value)} {unit} ·{" "}
        <span className="font-medium text-white">{formatPercent(item.percent)}%</span>
      </p>
    </div>
  );
}

type DonutChartProps = {
  title: string;
  items: DonutItem[];
  centerValue: string;
  centerLabel: string;
  unit: string; // satuan di tooltip, misalnya "orang"
  showCount?: boolean; // legend: "18 · 48,6%" bila true, "48,6%" bila false
};

export function DonutChart({
  title,
  items,
  centerValue,
  centerLabel,
  unit,
  showCount = false,
}: DonutChartProps) {
  const { expanded } = useCardExpand();

  return (
        <div
      className={cn(
        "min-w-0",
        expanded &&
          "mx-auto flex min-h-0 w-full max-w-xl flex-col sm:row-span-3 sm:grid sm:grid-rows-subgrid",
      )}
    >
      <p className={cn("mb-2 text-xs text-muted-foreground", expanded && "mb-3 text-center")}>
        {title}
      </p>

      {/* Diperbesar: donut mengisi sisa tinggi kartu, legend tetap di bawahnya */}
        <div className={cn("relative", expanded ? "min-h-56 flex-1" : "h-36 sm:h-32")}>
        <div className="absolute inset-0">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={items}
                dataKey="value"
                nameKey="label"
                innerRadius="68%"
                outerRadius="100%"
                startAngle={90}
                endAngle={-270}
                paddingAngle={1}
                strokeWidth={0}
              >
                {items.map((item) => (
                  <Cell key={item.key} fill={item.color} />
                ))}
              </Pie>
              <Tooltip content={<DonutTooltip unit={unit} />} />
            </PieChart>
          </ResponsiveContainer>
        </div>

        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-xl leading-none font-semibold text-brand-navy tabular-nums">
            {centerValue}
          </span>
          <span className="mt-1 text-xs text-muted-foreground">{centerLabel}</span>
        </div>
      </div>

      <ul className={cn("mt-3 space-y-1.5", expanded && "mt-4 shrink-0 space-y-2")}>
        {items.map((item) => (
          <li key={item.key} className="flex items-center justify-between gap-2 text-xs">
            <span className="flex min-w-0 items-center gap-2 text-muted-foreground">
              <span className="size-2 shrink-0 rounded-sm" style={{ background: item.color }} />
              <span className="truncate">{item.label}</span>
            </span>
            <span className="shrink-0 text-foreground tabular-nums">
              {showCount
                ? `${formatNumber(item.value)} · ${formatPercent(item.percent)}%`
                : `${formatPercent(item.percent)}%`}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}