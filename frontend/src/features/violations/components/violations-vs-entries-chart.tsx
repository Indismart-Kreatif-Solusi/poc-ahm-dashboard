"use client";

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  LabelList,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { useViolationsTimeseries } from "@/features/violations/hooks/use-violations-timeseries";
import type { ViolationsTimeseries } from "@/features/violations/types";
import { bucketLabel, hourOf } from "@/features/violations/utils";
import type { Granularity, Period, QueryInput } from "@/lib/api";
import { formatNumber } from "@/lib/format";

const AXIS_TICK = { fontSize: 10, fill: "var(--muted-foreground)" };

// Jam operasional pada sumbu X (Figma: 06:00 → 22:00). Dipakai hanya untuk
// menambah padding di ujung kanan, bukan untuk membuang bucket malam.
const OPEN_HOUR = 6;
const CLOSE_HOUR = 22;

// Langkah pembulatan batas atas sumbu kanan (orang masuk). Figma memakai
// kelipatan 200 karena datanya besar, tetapi angka itu tidak boleh dipaksa:
// saat data cuma belasan orang per jam, garisnya menempel di dasar chart.
const ENTRY_STEPS = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10] as const;

/**
 * Batas atas sumbu kanan yang tetap "bulat" dan mengikuti besar data.
 * Contoh: maks 10 -> 10, maks 15 -> 15, maks 266 -> 300, maks 3412 -> 4000.
 * Nilai minimum 5 supaya garis bantu tidak berubah jadi pecahan.
 */
function niceEntriesMax(dataMax: number): number {
  if (!Number.isFinite(dataMax) || dataMax <= 0) return 5;

  const magnitude = 10 ** Math.floor(Math.log10(dataMax));
  const normalized = dataMax / magnitude;
  const step = ENTRY_STEPS.find((candidate) => normalized <= candidate) ?? 10;

  return Math.max(5, step * magnitude);
}

// Granularitas bucket mengikuti periode (kontrak bagian 1).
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

/** Satu titik chart: `null` = jam tanpa data, supaya batang/garis tidak digambar. */
type ChartRow = {
  bucket_start: string;
  total: number | null;
  entries: number | null;
};

/**
 * Susun baris chart dari response V2.
 *
 * Untuk bucket per jam, hanya hari terakhir yang digambar (Figma menampilkan
 * "hari ini" saja) lalu dipad sampai jam tutup, sehingga sumbu X tetap penuh
 * 06:00 → 22:00 walau data berhenti di jam berjalan.
 *
 * Semua bucket hari itu ikut digambar, termasuk 00:00–05:00. Sebelumnya bucket
 * sebelum jam buka dibuang, akibatnya pelanggaran shift malam hilang dari chart
 * dan total batangnya bisa berbeda dengan kartu Total Pelanggaran.
 */
function buildRows(data: ViolationsTimeseries): ChartRow[] {
  const { series, granularity } = data;

  if (granularity !== "hour") {
    return series.map((bucket) => ({
      bucket_start: bucket.bucket_start,
      total: bucket.total,
      entries: bucket.entries,
    }));
  }

  const latest = series[series.length - 1]?.bucket_start;
  if (!latest) return [];

  const day = latest.slice(0, 10);
  const suffix = latest.slice(19); // offset "+07:00" dari backend
  const today = series.filter((bucket) => bucket.bucket_start.slice(0, 10) === day);

  const rows: ChartRow[] = today.map((bucket) => ({
    bucket_start: bucket.bucket_start,
    total: bucket.total,
    entries: bucket.entries,
  }));

  const lastHour = today.length ? hourOf(today[today.length - 1].bucket_start) : OPEN_HOUR - 1;

  for (let hour = Math.max(lastHour + 1, OPEN_HOUR); hour <= CLOSE_HOUR; hour += 1) {
    rows.push({
      bucket_start: `${day}T${String(hour).padStart(2, "0")}:00:00${suffix}`,
      total: null,
      entries: null,
    });
  }

  return rows;
}

type ChartTooltipProps = {
  active?: boolean;
  label?: string | number;
  granularity: Granularity;
  payload?: { dataKey?: string | number; value?: string | number }[];
};

function ChartTooltip({ active, label, granularity, payload }: ChartTooltipProps) {
  if (!active || !payload?.length) return null;

  const total = payload.find((item) => item.dataKey === "total")?.value;
  const entries = payload.find((item) => item.dataKey === "entries")?.value;

  if (total == null && entries == null) return null;

  return (
    <div className="rounded-lg bg-brand-navy px-3 py-2 text-xs text-white shadow-lg">
      <p className="mb-1 font-semibold">{bucketLabel(String(label ?? ""), granularity)}</p>
      {total != null && (
        <div className="flex items-center gap-2">
          <span className="size-2 rounded-sm bg-status-danger ring-1 ring-white/70" />
          <span className="text-white/70">Pelanggaran</span>
          <span className="ml-auto pl-3 font-medium">{total}</span>
        </div>
      )}
      {entries != null && (
        <div className="flex items-center gap-2">
          <span className="size-2 rounded-full bg-brand-teal ring-1 ring-white/70" />
          <span className="text-white/70">Orang masuk</span>
          <span className="ml-auto pl-3 font-medium">{formatNumber(Number(entries))}</span>
        </div>
      )}
    </div>
  );
}

function ChartBody({ data }: { data: ViolationsTimeseries }) {
  const rows = buildRows(data);
  const hasData = rows.some((row) => row.total !== null || row.entries !== null);

  if (!hasData) {
    return (
      <p className="py-10 text-center text-sm text-muted-foreground">
        Belum ada pelanggaran pada periode ini.
      </p>
    );
  }

  return (
    <>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <span className="h-0 w-4 border-t-2 border-dashed border-brand-teal" />
          Orang masuk (sumbu kanan)
        </span>
        <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <span className="size-2 rounded-sm bg-status-danger" />
          Pelanggaran safe zone
        </span>
      </div>

      <div className="min-h-[15rem] w-full flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 18, right: 0, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--border)" />
            <XAxis
              dataKey="bucket_start"
              tickFormatter={(iso: string) =>
                data.granularity === "hour"
                  ? `${String(hourOf(iso)).padStart(2, "0")}:00`
                  : bucketLabel(iso, data.granularity)
              }
              tickLine={false}
              axisLine={false}
              tick={AXIS_TICK}
              minTickGap={6}
            />
            <YAxis
              yAxisId="violations"
              allowDecimals={false}
              domain={[0, (dataMax: number) => (dataMax < 1 ? 1 : dataMax)]}
              tickLine={false}
              axisLine={false}
              tick={AXIS_TICK}
              width={24}
            />
            <YAxis
              yAxisId="entries"
              orientation="right"
              // Batas atas mengikuti besar data (lihat niceEntriesMax), bukan
              // selalu kelipatan 200, supaya garis tetap terbaca saat entries
              // kecil dan tetap bulat saat entries ribuan.
              domain={[0, niceEntriesMax]}
              tickFormatter={(value: number) => formatNumber(value)}
              tickLine={false}
              axisLine={false}
              tick={AXIS_TICK}
              width={44}
            />
            <Tooltip
              content={<ChartTooltip granularity={data.granularity} />}
              cursor={{ fill: "var(--muted)", opacity: 0.5 }}
            />

            <Bar
              yAxisId="violations"
              dataKey="total"
              name="Pelanggaran"
              fill="var(--status-danger)"
              maxBarSize={11}
              radius={[3, 3, 0, 0]}
            >
              <LabelList
                dataKey="total"
                position="top"
                fontSize={11}
                fontWeight={600}
                fill="var(--brand-navy)"
                formatter={(value: unknown) => (Number(value) > 0 ? Number(value) : "")}
              />
            </Bar>

            <Line
              yAxisId="entries"
              dataKey="entries"
              name="Orang masuk"
              type="monotone"
              stroke="var(--brand-teal)"
              strokeWidth={1.5}
              strokeDasharray="4 4"
              dot={{ r: 2, fill: "var(--brand-teal)", strokeWidth: 0 }}
              activeDot={{ r: 3 }}
              connectNulls={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </>
  );
}

type ViolationsVsEntriesChartProps = {
  params: QueryInput;
  period: Period;
  onPeriodChange: (period: Period) => void;
};

/**
 * Chart "Pelanggaran per Jam" halaman Pelanggaran: batang pelanggaran (sumbu
 * kiri) berdampingan dengan garis orang masuk (sumbu kanan).
 *
 * Berbeda dari chart dashboard yang menumpuk dua jenis pelanggaran, di sini
 * yang dibandingkan adalah jumlah pelanggaran vs arus masuk orang.
 */
export function ViolationsVsEntriesChart({
  params,
  period,
  onPeriodChange,
}: ViolationsVsEntriesChartProps) {
  const { data, isError, error } = useViolationsTimeseries({
    ...params,
    period,
    includeEntries: true,
    granularity: GRANULARITY_BY_PERIOD[period],
  });

  return (
    <DashboardCard
      title="Pelanggaran per Jam"
      meta="(dibanding orang masuk)"
      action={
        <PeriodSelect value={period} onChange={onPeriodChange} label="Pilih periode pelanggaran" />
      }
      className="h-full"
      fillHeight
    >
      {isError && <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>}
      {!data && !isError && <Skeleton className="h-64 w-full" />}
      {data && <ChartBody data={data} />}
    </DashboardCard>
  );
}
