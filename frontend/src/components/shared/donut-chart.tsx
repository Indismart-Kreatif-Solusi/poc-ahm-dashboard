"use client";

import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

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

type DonutLegendProps = {
  items: DonutItem[];
  showCount?: boolean; // tampilkan jumlah sebelum persen, mis. "11 · 57,9%"
  className?: string;
};

/**
 * Daftar keterangan satu kolom: titik warna, label, lalu angka rata kanan.
 * Dipisah dari donut supaya beberapa donut bisa berbagi satu baris keterangan
 * dua kolom seperti Figma (zona di kiri, pelanggaran di kanan).
 */
export function DonutLegend({ items, showCount = false, className }: DonutLegendProps) {
  return (
    // content-start: baris tidak ikut meregang saat kolom sebelahnya lebih panjang
    // (dulu legend 2 item jadi berjarak jauh karena grid-nya stretch).
    <ul className={cn("grid content-start gap-y-1.5", className)}>
      {items.map((item) => (
        <li key={item.key} className="flex items-center gap-2 text-[11px]">
          <span className="flex min-w-0 flex-1 items-center gap-1.5 text-muted-foreground">
            <span className="size-2 shrink-0 rounded-sm" style={{ background: item.color }} />
            <span className="truncate">{item.label}</span>
          </span>
          {/* Angka rata kanan, menempel tepi kanan kolom seperti Figma */}
          <span className="shrink-0 text-right text-foreground tabular-nums">
            {showCount
              ? `${formatNumber(item.value)} · ${formatPercent(item.percent)}%`
              : `${formatPercent(item.percent)}%`}
          </span>
        </li>
      ))}
    </ul>
  );
}

type DonutChartProps = {
  title: string;
  items: DonutItem[];
  centerValue: string;
  centerLabel: string;
  unit: string; // satuan di tooltip, misalnya "orang"
  showLegend?: boolean; // false bila keterangan digambar bersama donut lain
};

export function DonutChart({
  title,
  items,
  centerValue,
  centerLabel,
  unit,
  showLegend = true,
}: DonutChartProps) {
  return (
    <div className="flex min-w-0 flex-col">
      <p className="mb-2 text-xs text-muted-foreground">{title}</p>

      <div className="relative mx-auto aspect-square h-40 max-w-full">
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

      {showLegend && <DonutLegend items={items} className="mt-3" />}
    </div>
  );
}
