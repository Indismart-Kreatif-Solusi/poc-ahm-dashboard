"use client";

import { Image as ImageIcon, ImageOff } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { CardError } from "@/components/shared/card-error";
import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import { SnapshotDialog } from "@/features/detection-history/components/snapshot-dialog";
import { useDetections } from "@/features/detection-history/hooks/use-detections";
import type { Detection } from "@/features/detection-history/types";
import { todayWib } from "@/lib/clock";
import { formatClockSeconds, formatNumber } from "@/lib/format";

/** Jumlah thumbnail yang ditampilkan (Figma: 12 terbaru). */
const SNAPSHOT_LIMIT = 12;
const SKELETON_ITEMS = 8;

type ViolationSnapshotGalleryProps = {
  zoneId: number | null;
};

/**
 * Kartu "Snapshot Pelanggaran": grid thumbnail pelanggaran terbaru hari ini.
 *
 * Sumber D1 `GET /detections?type=safe_zone_violation&has_snapshot=true&per_page=12`.
 * Klik thumbnail membuka snapshot lewat `SnapshotDialog`.
 */
export function ViolationSnapshotGallery({ zoneId }: ViolationSnapshotGalleryProps) {
  const [openItem, setOpenItem] = useState<Detection | null>(null);
  const today = todayWib();

  const { data, meta, isError, error, refetch } = useDetections({
    type: "safe_zone_violation",
    hasSnapshot: true,
    zoneId,
    startDate: today,
    endDate: today,
    perPage: SNAPSHOT_LIMIT,
  });

  const description = meta
    ? `(${formatNumber(Math.min(SNAPSHOT_LIMIT, meta.total))} terbaru dari ${formatNumber(meta.total)} hari ini)`
    : undefined;

  return (
    <>
      <DashboardCard
        title="Snapshot Pelanggaran"
        icon={ImageIcon}
        description={description}
        action={
          <Link
            href="/dashboard"
            className="text-xs font-medium text-brand-ungu hover:underline"
          >
            Lihat semua di History Deteksi
          </Link>
        }
        className="h-full"
      >
        {isError ? (
          <CardError error={error as Error} onRetry={() => refetch()} />
        ) : !data ? (
          <div className="grid grid-cols-2 gap-x-3 gap-y-4 sm:grid-cols-3 xl:grid-cols-4">
            {Array.from({ length: SKELETON_ITEMS }, (_, index) => (
              <div key={index} className="space-y-2">
                <Skeleton className="aspect-[16/10] w-full rounded-lg" />
                <Skeleton className="h-3 w-3/4" />
              </div>
            ))}
          </div>
        ) : data.length === 0 ? (
          <p className="py-10 text-center text-sm text-muted-foreground">
            Belum ada snapshot pelanggaran hari ini.
          </p>
        ) : (
          <ul className="grid grid-cols-2 gap-x-3 gap-y-4 sm:grid-cols-3 xl:grid-cols-4">
            {data.map((item) => (
              <li key={item.id} className="min-w-0">
                <SnapshotThumb item={item} onOpen={() => setOpenItem(item)} />
              </li>
            ))}
          </ul>
        )}
      </DashboardCard>

      <SnapshotDialog detection={openItem} onClose={() => setOpenItem(null)} />
    </>
  );
}

/**
 * Satu thumbnail + keterangan.
 *
 * `thumbnail_url` bisa berupa signed URL yang kedaluwarsa atau gagal dimuat,
 * jadi kegagalan gambar diganti placeholder, bukan dibiarkan jadi ikon rusak.
 */
function SnapshotThumb({ item, onOpen }: { item: Detection; onOpen: () => void }) {
  const [failed, setFailed] = useState(false);
  const src = item.thumbnail_url ?? item.snapshot_url;

  return (
    <button
      type="button"
      onClick={onOpen}
      className="group block w-full min-w-0 text-left focus-visible:outline-none"
    >
      <div className="relative aspect-[16/10] overflow-hidden rounded-lg bg-brand-navy ring-1 ring-foreground/10 transition-shadow group-hover:ring-2 group-hover:ring-brand-ungu/50 group-focus-visible:ring-2 group-focus-visible:ring-brand-ungu/60">
        {src && !failed ? (
          // eslint-disable-next-line @next/next/no-img-element -- URL signed dari backend, domain dinamis
          <img
            src={src}
            alt={`Snapshot ${item.event_code}`}
            className="size-full object-cover"
            onError={() => setFailed(true)}
          />
        ) : (
          <div className="flex size-full items-center justify-center text-white/50">
            <ImageOff className="size-5" />
          </div>
        )}
      </div>

      <p className="mt-2 truncate text-xs font-medium text-foreground">
        {item.event_code} · {formatClockSeconds(item.detected_at)}
      </p>
      <p className="truncate text-xs text-muted-foreground">
        {item.zone.name} · {item.camera.code}
      </p>
    </button>
  );
}
