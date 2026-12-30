"use client";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { useCameraEventCounts } from "@/features/occupancy/hooks/use-camera-event-counts";
import type { CameraEventCount } from "@/features/occupancy/types";
import type { Period, QueryInput } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

type OccupancyDetectionLogCardProps = {
  params: QueryInput;
  period: Period;
  onPeriodChange: (period: Period) => void;
};

function CameraRow({ item }: { item: CameraEventCount }) {
  const online = item.camera.status === "online";

  return (
    <li className="flex items-start justify-between gap-3">
      <div className="flex min-w-0 items-start gap-2">
        {/* Titik status: hijau online, merah offline (Figma) */}
        <span
          aria-hidden
          className={cn(
            "mt-1.5 size-2 shrink-0 rounded-full",
            online ? "bg-status-safe" : "bg-status-danger",
          )}
        />
        <div className="min-w-0">
          <p className="truncate text-xs font-medium text-foreground">{item.camera.name}</p>
          <p className="truncate text-[11px] text-muted-foreground">
            {item.zone.name} · {item.camera.status}
          </p>
        </div>
      </div>
      <span className="shrink-0 text-xs tabular-nums text-foreground">
        {item.event_count === null ? "–" : `${formatNumber(item.event_count)} event`}
      </span>
    </li>
  );
}

/**
 * Kartu "Log Deteksi" dari C6 `GET /cameras/event-counts`.
 *
 * Kamera offline tidak punya hitungan (`event_count` null), jadi ditampilkan
 * sebagai "–" seperti di Figma — bukan 0, karena 0 berarti "ada event nol".
 */
export function OccupancyDetectionLogCard({
  params,
  period,
  onPeriodChange,
}: OccupancyDetectionLogCardProps) {
  const { data, isError, error } = useCameraEventCounts({ ...params, period });

  const periodSelect = (
    <PeriodSelect value={period} onChange={onPeriodChange} label="Pilih periode log deteksi" />
  );

  return (
    <DashboardCard title="Log Deteksi" action={periodSelect} className="h-full" fillHeight>
      {isError && (
        <p className="text-sm text-status-danger">
          Gagal memuat log deteksi: {error?.message}
        </p>
      )}

      {!data && !isError && (
        <div className="space-y-3">
          {Array.from({ length: 6 }, (_, index) => (
            <Skeleton key={index} className="h-8 w-full" />
          ))}
        </div>
      )}

      {data && data.length === 0 && (
        <p className="text-sm text-muted-foreground">Belum ada event pada filter ini.</p>
      )}

      {data && data.length > 0 && (
        <ul className="space-y-3">
          {data.map((item) => (
            <CameraRow key={item.camera.id} item={item} />
          ))}
        </ul>
      )}
    </DashboardCard>
  );
}
