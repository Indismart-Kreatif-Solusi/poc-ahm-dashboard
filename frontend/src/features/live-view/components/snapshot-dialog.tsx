"use client";

import { ImageOff } from "lucide-react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { useDetection } from "@/features/detection-history/hooks/use-detection";
import { CardError } from "@/features/live-view/components/card-error";
import { formatDateTimeSeconds } from "@/lib/format";

type SnapshotDialogProps = {
  /** ID deteksi yang dibuka; `null` = dialog tertutup. */
  detectionId: number | null;
  onClose: () => void;
};

/** Detail snapshot pelanggaran ("Buka snapshot"). Data dari D2 `GET /detections/{id}`. */
export function SnapshotDialog({ detectionId, onClose }: SnapshotDialogProps) {
  const detail = useDetection(detectionId);
  const d = detail.data;

  return (
    <Dialog open={detectionId !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-[760px]">
        <DialogHeader>
          <DialogTitle>{d ? `Snapshot ${d.event_code}` : "Snapshot pelanggaran"}</DialogTitle>
          <DialogDescription>{d?.description ?? "Memuat detail deteksi…"}</DialogDescription>
        </DialogHeader>

        {detail.error ? (
          <CardError error={detail.error} onRetry={() => detail.refetch()} />
        ) : !d ? (
          <Skeleton className="aspect-video w-full rounded-xl" />
        ) : (
          <>
            <div className="relative aspect-video overflow-hidden rounded-xl bg-brand-navy">
              {d.snapshot_url ? (
                <>
                  {/* eslint-disable-next-line @next/next/no-img-element -- URL signed dari backend, domain dinamis */}
                  <img
                    src={d.snapshot_url}
                    alt={`Snapshot ${d.event_code}`}
                    className="size-full object-cover"
                  />
                  {d.bounding_boxes.map((box, index) => (
                    <div
                      key={index}
                      className="absolute rounded-sm border-2 border-status-danger"
                      style={{
                        left: `${box.x * 100}%`,
                        top: `${box.y * 100}%`,
                        width: `${box.w * 100}%`,
                        height: `${box.h * 100}%`,
                      }}
                    >
                      <span className="absolute -top-5 left-0 rounded-sm bg-status-danger px-1 text-[10px] font-medium whitespace-nowrap text-white">
                        {box.label} · {Math.round(d.confidence * 100)}%
                      </span>
                    </div>
                  ))}
                </>
              ) : (
                <div className="flex size-full flex-col items-center justify-center gap-2 text-white/60">
                  <ImageOff className="size-6" />
                  <p className="text-xs">Snapshot tidak tersedia</p>
                </div>
              )}
            </div>

            <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-xs sm:grid-cols-4">
              <Info label="Waktu" value={`${formatDateTimeSeconds(d.detected_at)} WIB`} />
              <Info label="Jenis" value={d.type_label} />
              <Info
                label="Zona"
                value={`${d.zone.name}${d.zone.type_label ? ` · ${d.zone.type_label}` : ""}`}
              />
              <Info label="Kamera" value={d.camera.name || d.camera.code} />
            </dl>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <div className="space-y-0.5">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="font-medium text-foreground">{value}</dd>
    </div>
  );
}
