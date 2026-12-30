"use client";

import { Image as ImageIcon, ShieldAlert } from "lucide-react";

import { CardError } from "@/components/shared/card-error";
import { DashboardCard } from "@/components/shared/dashboard-card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDetections } from "@/features/detection-history/hooks/use-detections";
import { useSnapshotSrc } from "@/features/detection-history/hooks/use-snapshot-src";
import type { Detection } from "@/features/detection-history/types";
import { useNow } from "@/features/live-view/hooks/use-now";
import { formatRelative } from "@/features/live-view/utils";
import { useOccupancyZones } from "@/features/occupancy/hooks/use-occupancy-zones";
import { formatClockSeconds, formatNumber } from "@/lib/format";

type LatestViolationCardProps = {
  zoneId: number | null;
  onOpenSnapshot: (detection: Detection) => void;
};

/**
 * Card "Pelanggaran Terakhir".
 * - D1 `GET /detections?type=safe_zone_violation&per_page=1`
 * - O2 `GET /occupancy/zones?period=live` untuk baris "Isi zona saat ini"
 */
export function LatestViolationCard({ zoneId, onOpenSnapshot }: LatestViolationCardProps) {
  const now = useNow();
  const latest = useDetections({ type: "safe_zone_violation", zoneId, perPage: 1 });
  const occupancy = useOccupancyZones({ period: "live" });

  const item = latest.data?.[0];
  const zoneOccupancy = item
    ? occupancy.data?.find((row) => row.zone.id === item.zone.id)
    : undefined;
  const { src: thumbnailSrc, onError: onThumbnailError } = useSnapshotSrc(
    item?.thumbnail_url ?? item?.snapshot_url,
  );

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
            onClick={() => onOpenSnapshot(item)}
            aria-label={`Buka snapshot ${item.event_code}`}
            className="relative flex aspect-video items-center justify-center overflow-hidden rounded-lg bg-brand-navy focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- URL signed dari backend, domain dinamis */}
            <img
              src={thumbnailSrc}
              alt=""
              className="size-full object-cover"
              onError={onThumbnailError}
            />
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
            onClick={() => onOpenSnapshot(item)}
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
