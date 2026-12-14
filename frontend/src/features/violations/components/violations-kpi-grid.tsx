"use client";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { TrendText } from "@/features/dashboard/components/trend-text";
import { useViolationsSummary } from "@/features/violations/hooks/use-violations-summary";
import type { Period, QueryInput } from "@/lib/api";
import { formatDecimal, formatNumber } from "@/lib/format";

type ViolationsKpiGridProps = {
  /** Filter global halaman (chip "Filter area"). */
  params: QueryInput;
  /** Satu periode untuk seluruh kartu, karena keempat KPI berasal dari V1 yang sama. */
  period: Period;
  onPeriodChange: (period: Period) => void;
};

// Judul kartu tetap (bukan data), dipakai juga saat kerangka/error ditampilkan.
const TITLES = [
  "Total Pelanggaran",
  "Zona Terbanyak",
  "Kamera Terbanyak",
  "Pelanggaran per Orang Masuk",
] as const;

function KpiCard({
  title,
  action,
  children,
}: {
  title: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    // Isi kartu didorong ke bawah: judul kartu keempat bisa terlipat dua baris
    // saat kolom sempit, sehingga angka antar kartu tetap sejajar (Figma).
    <DashboardCard title={title} action={action} fillHeight contentClassName="justify-end">
      {children}
    </DashboardCard>
  );
}

/**
 * Empat KPI halaman Pelanggaran (Figma: AHM - Pelanggaran).
 *
 * Semuanya dibaca dari satu response V1 `GET /violations/summary`, sehingga
 * angka Total Pelanggaran di sini selalu sama dengan card di Dashboard.
 */
export function ViolationsKpiGrid({ params, period, onPeriodChange }: ViolationsKpiGridProps) {
  const { data, isError, error } = useViolationsSummary({ ...params, period });

  const action = (
    <PeriodSelect value={period} onChange={onPeriodChange} label="Pilih periode pelanggaran" />
  );

  if (isError) {
    return (
      <Grid>
        {TITLES.map((title) => (
          <KpiCard key={title} title={title} action={action}>
            <p className="text-sm text-status-danger">
              Gagal memuat data: {error?.message ?? "tidak diketahui"}
            </p>
          </KpiCard>
        ))}
      </Grid>
    );
  }

  if (!data) {
    return (
      <Grid>
        {TITLES.map((title) => (
          <KpiCard key={title} title={title} action={action}>
            <Skeleton className="h-16 w-full" />
          </KpiCard>
        ))}
      </Grid>
    );
  }

  const { total, change_pct_vs_previous, previous_label, top_zone, top_camera } = data;
  const rate = data.rate_per_1000_entries;
  const rising = (change_pct_vs_previous ?? 0) > 0;

  return (
    <Grid>
      <KpiCard title={TITLES[0]} action={action}>
        <p className="text-2xl font-semibold text-brand-navy tabular-nums">{formatNumber(total)}</p>
        {/* Pelanggaran naik = buruk (merah), turun = baik (hijau) — kontrak bagian 4. */}
        {change_pct_vs_previous === null ? (
          <p className="text-xs text-muted-foreground">Belum ada pembanding</p>
        ) : (
          <TrendText
            value={change_pct_vs_previous}
            className={rising ? "text-status-danger" : "text-status-safe"}
          >
            {formatDecimal(Math.abs(change_pct_vs_previous))}% vs {previous_label}
          </TrendText>
        )}
      </KpiCard>

      <KpiCard title={TITLES[1]} action={action}>
        {top_zone ? (
          <>
            <p className="text-2xl font-semibold text-brand-navy">{top_zone.name}</p>
            <p className="text-xs text-muted-foreground">
              <span className="font-medium text-status-danger">
                {formatNumber(top_zone.count)} pelanggaran
              </span>{" "}
              · {formatNumber(Math.round(top_zone.pct))}% dari total
            </p>
          </>
        ) : (
          <>
            <p className="text-2xl font-semibold text-muted-foreground">—</p>
            <p className="text-xs text-muted-foreground">Belum ada pelanggaran pada periode ini</p>
          </>
        )}
      </KpiCard>

      <KpiCard title={TITLES[2]} action={action}>
        {top_camera ? (
          <>
            <p className="text-2xl font-semibold text-brand-navy">{top_camera.code}</p>
            <p className="text-xs text-muted-foreground">
              {top_camera.zone_name} · {formatNumber(top_camera.count)} pelanggaran
            </p>
          </>
        ) : (
          <>
            <p className="text-2xl font-semibold text-muted-foreground">—</p>
            <p className="text-xs text-muted-foreground">Belum ada pelanggaran pada periode ini</p>
          </>
        )}
      </KpiCard>

      <KpiCard title={TITLES[3]} action={action}>
        <p className="text-2xl font-semibold text-brand-navy tabular-nums">
          {rate.value === null ? "—" : formatDecimal(rate.value)} / {formatNumber(1000)}
        </p>
        <p className="text-xs text-muted-foreground">
          {rate.entries === 0
            ? "Belum ada orang masuk pada periode ini"
            : `${formatNumber(rate.violations)} pelanggaran dari ${formatNumber(rate.entries)} orang masuk`}
        </p>
      </KpiCard>
    </Grid>
  );
}

function Grid({ children }: { children: React.ReactNode }) {
  return (
    <section aria-label="Ringkasan pelanggaran" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {children}
    </section>
  );
}
