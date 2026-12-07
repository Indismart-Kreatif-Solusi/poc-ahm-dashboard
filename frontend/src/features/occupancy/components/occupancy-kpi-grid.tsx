"use client";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { TrendText } from "@/features/dashboard/components/trend-text";
import { OCCUPANCY_THRESHOLDS } from "@/features/occupancy/constants";
import { useOccupancySummary } from "@/features/occupancy/hooks/use-occupancy-summary";
import type { Period, QueryInput } from "@/lib/api";
import { formatDecimal, formatNumber } from "@/lib/format";

type OccupancyKpiGridProps = {
  /** Filter global halaman (chip "Filter area"). */
  params: QueryInput;
  /** Satu periode untuk seluruh kartu, karena keempat KPI berasal dari O1 yang sama. */
  period: Period;
  onPeriodChange: (period: Period) => void;
};

// Judul kartu tetap (bukan data), dipakai juga saat kerangka/error ditampilkan.
const FALLBACK_TITLES = [
  "Orang di Area",
  "Masuk",
  "Keluar",
  `Zona ≥ ${OCCUPANCY_THRESHOLDS.warning}% Kapasitas`,
] as const;

function Grid({ children }: { children: React.ReactNode }) {
  return (
    <section aria-label="Ringkasan okupansi" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {children}
    </section>
  );
}

/**
 * Empat KPI halaman Okupansi (Figma: AHM - Okupansi).
 *
 * Semuanya dibaca dari satu response O1 `GET /occupancy/summary`, jadi angka
 * "Orang di Area" di sini selalu sama dengan card di Dashboard.
 * "Orang di Area" dan "Zona ≥ x%" bersifat live (tanpa periode), sedangkan
 * "Masuk" dan "Keluar" mengikuti dropdown periode seperti di Figma.
 */
export function OccupancyKpiGrid({ params, period, onPeriodChange }: OccupancyKpiGridProps) {
  const { data, isError, error } = useOccupancySummary({ ...params, period });

  const periodSelect = (
    <PeriodSelect value={period} onChange={onPeriodChange} label="Pilih periode arus orang" />
  );

  if (isError) {
    return (
      <Grid>
        {FALLBACK_TITLES.map((title) => (
          <DashboardCard key={title} title={title} fillHeight contentClassName="justify-end">
            <p className="text-sm text-status-danger">
              Gagal memuat data: {error?.message ?? "tidak diketahui"}
            </p>
          </DashboardCard>
        ))}
      </Grid>
    );
  }

  if (!data) {
    return (
      <Grid>
        {FALLBACK_TITLES.map((title) => (
          <DashboardCard key={title} title={title} fillHeight contentClassName="justify-end">
            <Skeleton className="h-16 w-full" />
          </DashboardCard>
        ))}
      </Grid>
    );
  }

  const over = data.zones_over_threshold;
  // Sesuai label Figma: "Selisih masuk – keluar = X orang di area".
  const difference = data.entries.count - data.exits.count;

  return (
    <Grid>
      <DashboardCard title="Orang di Area" meta="(live)" fillHeight contentClassName="justify-end">
        <p className="text-2xl font-semibold text-brand-navy tabular-nums">
          {formatNumber(data.current_count)}
        </p>
        <p className="text-xs text-muted-foreground">
          dari kapasitas {formatNumber(data.capacity)} ·{" "}
          {formatNumber(Math.round(data.utilization_pct))}% terisi
        </p>
      </DashboardCard>

      <DashboardCard title="Masuk" action={periodSelect} fillHeight contentClassName="justify-end">
        <p className="text-2xl font-semibold text-brand-navy tabular-nums">
          {formatNumber(data.entries.count)}
        </p>
        {/* Orang masuk bertambah bukan hal buruk, jadi arah naik tetap hijau (Figma). */}
        {data.entries.change_pct_vs_previous === null ? (
          <p className="text-xs text-muted-foreground">Belum ada pembanding periode sebelumnya</p>
        ) : (
          <TrendText value={data.entries.change_pct_vs_previous} className="text-status-safe">
            {formatDecimal(Math.abs(data.entries.change_pct_vs_previous))}% vs periode sebelumnya
          </TrendText>
        )}
      </DashboardCard>

      <DashboardCard title="Keluar" action={periodSelect} fillHeight contentClassName="justify-end">
        <p className="text-2xl font-semibold text-brand-navy tabular-nums">
          {formatNumber(data.exits.count)}
        </p>
        <p className="text-xs text-muted-foreground">
          Selisih masuk – keluar = {formatNumber(difference)} orang di area
        </p>
      </DashboardCard>

      <DashboardCard
        title={`Zona ≥ ${over.threshold_pct}% Kapasitas`}
        meta="(live)"
        fillHeight
        contentClassName="justify-end"
      >
        <p className="text-2xl font-semibold text-brand-navy tabular-nums">
          {over.count} dari {over.total_zones} zona
        </p>
        {over.zones.length > 0 ? (
          <p className="text-xs font-medium text-status-warning">
            {over.zones.map((zone) => `${zone.name} ${zone.utilization_pct}%`).join(" · ")}
          </p>
        ) : (
          <p className="text-xs text-muted-foreground">Tidak ada zona di atas ambang.</p>
        )}
      </DashboardCard>
    </Grid>
  );
}
