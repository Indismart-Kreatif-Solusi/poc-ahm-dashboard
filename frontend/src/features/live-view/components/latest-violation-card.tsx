"use client";

import { Image as ImageIcon, ShieldAlert } from "lucide-react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDetections } from "@/features/detection-history/hooks/use-detections";
import { CardError } from "@/features/live-view/components/card-error";
import { useReferenceNow } from "@/features/live-view/hooks/use-reference-now";
import { formatClockSeconds, formatRelative } from "@/features/live-view/utils";
import { useOccupancyZones } from "@/features/occupancy/hooks/use-occupancy-zones";
import { formatNumber } from "@/lib/format";

type LatestViolationCardProps = {
  zoneId: number | null;
  onOpenSnapshot: (detectionId: number) => void;
};

/**
 * Card "Pelanggaran Terakhir".
 * - D1 `GET /detections?type=safe_zone_violation&per_page=1`
 * - O2 `GET /occupancy/zones?period=live` untuk baris "Isi zona saat ini"
 */
export function LatestViolationCard({ zoneId, onOpenSnapshot }: LatestViolationCardProps) {
  const now = useReferenceNow();
  const latest = useDetections({ type: "safe_zone_violation", zoneId, perPage: 1 });
  const occupancy = useOccupancyZones({ period: "live" });

  const item = latest.data?.[0];
  const zoneOccupancy = item
    ? occupancy.data?.find((row) => row.zone.id === item.zone.id)
    : undefined;

  return (
    <DashboardCard
      title="Pelanggaran Terakhir"
      icon={ShieldAlert}
      description={item && now ? `(${formatRelative(item.detected_at, now)})` : undefined}
      contentClassName="flex flex-col gap-3"
    >
      {latest.error && !latest.data ? (
        <CardError error={latest.error} onRetry={() => latest.refetch()} />
      ) : !latest.data ? (
        <>
          <Skeleton className="aspect-video w-full rounded-lg" />
          <Skeleton className="h-5 w-2/3" />
          <Skeleton className="h-28 w-full" />
        </>
      ) : !item ? (
        <p className="py-10 text-center text-sm text-muted-foreground">
          Belum ada pelanggaran hari ini.
        </p>
      ) : (
        <>
          <button
            type="button"
            onClick={() => onOpenSnapshot(item.id)}
            aria-label={`Buka snapshot ${item.event_code}`}
            className="relative flex aspect-video items-center justify-center overflow-hidden rounded-lg bg-brand-navy focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
          >
            {item.thumbnail_url ? (
              // eslint-disable-next-line @next/next/no-img-element -- URL signed dari backend, domain dinamis
              <img src={item.thumbnail_url} alt="" className="size-full object-cover" />
            ) : (
              <ImageIcon className="size-6 text-white/40" />
            )}
          </button>

          <div className="space-y-0.5">
            <p className="text-[15px] font-semibold text-brand-navy">{item.type_label}</p>
            <p className="text-xs text-muted-foreground">
              Terekam kamera {item.camera.code} di zona {item.zone.name}
              {item.snapshot_url ? " · snapshot tersimpan" : ""}
            </p>
          </div>

          <dl className="divide-y rounded-lg border text-xs">
            <InfoRow label="Waktu" value={`${formatClockSeconds(item.detected_at)} WIB`} />
            <InfoRow
              label="Zona"
              value={`${item.zone.name}${item.zone.type_label ? ` · ${item.zone.type_label}` : ""}`}
            />
            <InfoRow label="Kamera" value={`${item.camera.code} · ${item.zone.name}`} />
            <InfoRow
              label="Isi zona saat ini"
              value={
                zoneOccupancy
                  ? `${formatNumber(zoneOccupancy.current_count)} / ${formatNumber(zoneOccupancy.capacity)} orang`
                  : occupancy.error
                    ? "-"
                    : "Memuat…"
              }
            />
          </dl>

          <Button
            variant="outline"
            className="w-full"
            disabled={!item.snapshot_url}
            onClick={() => onOpenSnapshot(item.id)}
          >
            <ImageIcon /> Buka snapshot
          </Button>
        </>
      )}
    </DashboardCard>
  );
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3 px-3 py-2">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-medium text-foreground">{value}</dd>
    </div>
  );
}
