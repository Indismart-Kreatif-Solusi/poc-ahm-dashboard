"use client";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { usePredictionsSummary } from "@/features/prediction/hooks/use-predictions-summary";
import type { Period, QueryInput } from "@/lib/api";
import { formatClock, formatNumber } from "@/lib/format";

type PredictionKpiGridProps = {
  /** Filter global halaman (chip "Filter area"). */
  params: QueryInput;
  period: Period;
  onPeriodChange: (period: Period) => void;
};

const TITLES = ["Prediksi Puncak", "Zona Diprediksi ≥ 90%"] as const;

function Grid({ children }: { children: React.ReactNode }) {
  return (
    <section aria-label="Ringkasan prediksi" className="grid gap-3 sm:grid-cols-2">
      {children}
    </section>
  );
}

/**
 * Dua KPI halaman Prediksi (Figma: AHM - Prediksi).
 *
 * Keduanya dari satu response P1 `GET /predictions/summary`, jadi angka
 * "Prediksi Puncak" di sini sama dengan yang tampil di Dashboard.
 */
export function PredictionKpiGrid({ params, period, onPeriodChange }: PredictionKpiGridProps) {
  const { data, isError, error } = usePredictionsSummary({ ...params, period });

  const periodSelect = (
    <PeriodSelect value={period} onChange={onPeriodChange} label="Pilih periode prediksi" />
  );

  if (isError) {
    return (
      <Grid>
        {TITLES.map((title) => (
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
        {TITLES.map((title) => (
          <DashboardCard key={title} title={title} fillHeight contentClassName="justify-end">
            <Skeleton className="h-16 w-full" />
          </DashboardCard>
        ))}
      </Grid>
    );
  }

  const { predicted_peak: peak, zones_over_threshold: over } = data;

  return (
    <Grid>
      <DashboardCard title={TITLES[0]} action={periodSelect} fillHeight contentClassName="justify-end">
        {peak ? (
          <>
            <p className="text-2xl font-semibold text-brand-navy tabular-nums">
              {formatNumber(peak.count)} orang
            </p>
            <p className="text-xs font-medium text-status-warning">
              pukul {formatClock(peak.at)}
              {peak.utilization_pct === null
                ? ""
                : ` · ${peak.utilization_pct}% dari kapasitas ${formatNumber(data.capacity)}`}
            </p>
          </>
        ) : (
          <>
            <p className="text-2xl font-semibold text-muted-foreground">—</p>
            <p className="text-xs text-muted-foreground">
              {/* Backend tidak menghitung agregat bila ada zona tanpa riwayat,
                  jadi sebutkan berapa zona yang sudah punya prediksi. */}
              {over.forecasted_zones < over.total_zones
                ? `Belum ada prediksi puncak — baru ${over.forecasted_zones} dari ${over.total_zones} zona punya riwayat.`
                : "Belum ada prediksi puncak untuk periode ini"}
            </p>
          </>
        )}
      </DashboardCard>

      <DashboardCard title={TITLES[1]} action={periodSelect} fillHeight contentClassName="justify-end">
        <p className="text-2xl font-semibold text-brand-navy tabular-nums">
          {over.count} dari {over.total_zones} zona
        </p>
        {over.zones.length > 0 ? (
          <p className="text-xs font-medium text-status-danger">
            {over.zones
              .map((zone) => `${zone.name} ${zone.predicted_utilization_pct}%`)
              .join(" · ")}
          </p>
        ) : (
          <p className="text-xs text-muted-foreground">Tidak ada zona di atas ambang.</p>
        )}
      </DashboardCard>
    </Grid>
  );
}
