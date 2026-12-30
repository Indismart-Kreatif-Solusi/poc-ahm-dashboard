"use client";

import { ShieldAlert } from "lucide-react";
import Link from "next/link";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import { useDetections } from "@/features/detection-history/hooks/use-detections";
import type { Detection } from "@/features/detection-history/types";
import { CardError } from "@/components/shared/card-error";
import { todayWib } from "@/lib/clock";
import { formatClock, formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

const RECENT_LIMIT = 20;

type RecentViolationsCardProps = {
  zoneId: number | null;
  onOpenSnapshot: (detection: Detection) => void;
  className?: string;
};

/**
 * Card "Pelanggaran Terbaru" (daftar terbaru + jumlah hari ini).
 * D1 `GET /detections?type=safe_zone_violation&start_date=…&end_date=…&per_page=…`
 */
export function RecentViolationsCard({
  zoneId,
  onOpenSnapshot,
  className,
}: RecentViolationsCardProps) {
  const today = todayWib();
  const recent = useDetections({
    type: "safe_zone_violation",
    zoneId,
    startDate: today,
    endDate: today,
    perPage: RECENT_LIMIT,
  });

  const items = recent.data;

  return (
    <DashboardCard
      title="Pelanggaran Terbaru"
      icon={ShieldAlert}
      className={cn("xl:min-h-0", className)}
      fillHeight
      description={recent.meta ? `(${formatNumber(recent.meta.total)} hari ini)` : undefined}
      action={
        // History Deteksi ada di halaman Dashboard
        <Link href="/dashboard" className="text-xs font-medium text-brand-ungu hover:underline">
          Lihat di History Deteksi
        </Link>
      }
    >
      {recent.error && !items ? (
        <CardError error={recent.error} onRetry={() => recent.refetch()} />
      ) : !items ? (
        <div className="space-y-1.5">
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <p className="py-8 text-center text-sm text-muted-foreground">
          Belum ada pelanggaran hari ini.
        </p>
      ) : (
        <ul className="-mr-1 flex max-h-[420px] flex-col gap-1.5 overflow-y-auto pr-1 xl:max-h-none xl:min-h-0 xl:flex-1 xl:[contain:size]">
          {items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => onOpenSnapshot(item)}
                className="flex w-full items-center gap-3 rounded-lg border px-3 py-2 text-left transition-colors hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/40 focus-visible:outline-none"
              >
                <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-status-danger/10 text-status-danger">
                  <ShieldAlert className="size-3.5" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-xs font-medium text-foreground">
                    {item.type_label}
                  </span>
                  <span className="block truncate text-xs text-muted-foreground">
                    {item.zone.name} · {item.camera.code}
                  </span>
                </span>
                <span className="shrink-0 text-xs text-muted-foreground tabular-nums">
                  {formatClock(item.detected_at)}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </DashboardCard>
  );
}
