"use client";

import { CardError } from "@/components/shared/card-error";
import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { useViolationsBreakdown } from "@/features/violations/hooks/use-violations-breakdown";
import type { Period, QueryInput } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Pengelompokan yang dipakai halaman ini (V3 juga mendukung `type` untuk donut). */
type RankGroupBy = "zone" | "camera";

type ViolationRankCardProps = {
  title: string;
  groupBy: RankGroupBy;
  params: QueryInput;
  period: Period;
  onPeriodChange: (period: Period) => void;
  className?: string;
};

const SKELETON_ROWS = 5;

/**
 * Kartu peringkat pelanggaran (per Zona / per Kamera).
 *
 * Satu komponen dipakai dua kali; bedanya hanya `group_by` yang dikirim ke
 * V3 `GET /violations/breakdown`. Urutan mengikuti jumlah terbanyak.
 */
export function ViolationRankCard({
  title,
  groupBy,
  params,
  period,
  onPeriodChange,
  className,
}: ViolationRankCardProps) {
  const { data, isError, error, refetch } = useViolationsBreakdown({
    ...params,
    period,
    groupBy,
  });

  const items = data ? [...data.items].sort((a, b) => b.count - a.count) : undefined;

  return (
    <DashboardCard
      title={title}
      action={
        <PeriodSelect value={period} onChange={onPeriodChange} label={`Pilih periode ${title}`} />
      }
      className={cn("h-full", className)}
    >
      {isError ? (
        <CardError error={error as Error} onRetry={() => refetch()} />
      ) : !items ? (
        <div className="space-y-3">
          {Array.from({ length: SKELETON_ROWS }, (_, index) => (
            <Skeleton key={index} className="h-6 w-full" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted-foreground">
          Belum ada pelanggaran pada periode ini.
        </p>
      ) : (
        <ul className="flex flex-col gap-3">
          {items.map((item) => (
            <li key={String(item.key)} className="space-y-1.5">
              <div className="flex items-baseline justify-between gap-3">
                <p className="min-w-0 truncate text-sm text-foreground">{item.label}</p>
                <p className="shrink-0 text-sm font-semibold text-foreground tabular-nums">
                  {formatNumber(item.count)}
                  <span className="ml-2 text-xs font-normal text-muted-foreground">
                    {formatNumber(Math.round(item.pct))}%
                  </span>
                </p>
              </div>
              <div className="h-1 w-full overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full rounded-full bg-status-danger"
                  style={{ width: `${Math.min(item.pct, 100)}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </DashboardCard>
  );
}
