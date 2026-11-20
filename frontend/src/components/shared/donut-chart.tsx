"use client";

import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import { formatNumber, formatPercent } from "@/lib/format";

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
    <div className="rounded-lg border bg-card px-3 py-2 text-xs shadow-md">
      <div className="flex items-center gap-2">
        <span className="size-2.5 rounded-full" style={{ background: item.color }} />
        <span className="font-semibold text-foreground">{item.label}</span>
      </div>
      <p className="mt-1 text-muted-foreground">
        {formatNumber(item.value)} {unit} ·{" "}
        <span className="font-medium text-foreground">{formatPercent(item.percent)}%</span>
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
  return (
    <div className="min-w-0">
      <p className="mb-2 text-xs text-muted-foreground">{title}</p>

      <div className="relative h-40">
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

        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-xl leading-none font-semibold text-brand-navy tabular-nums">
            {centerValue}
          </span>
          <span className="mt-1 text-xs text-muted-foreground">{centerLabel}</span>
        </div>
      </div>

      <ul className="mt-3 space-y-1.5">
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
