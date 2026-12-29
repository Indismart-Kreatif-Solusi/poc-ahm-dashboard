"use client";

import { ImageOff } from "lucide-react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useSnapshotSrc } from "@/features/detection-history/hooks/use-snapshot-src";
import type { Detection } from "@/features/detection-history/types";
import { formatDateTimeSeconds } from "@/lib/format";

type SnapshotDialogProps = {
  /** Deteksi yang dibuka; `null` = dialog tertutup. */
  detection: Detection | null;
  onClose: () => void;
};

/**
 * Detail snapshot pelanggaran ("Buka snapshot").
 *
 * Endpoint D2 `GET /detections/{id}` dibatalkan mentor, jadi dialog memakai
 * item D1 yang diklik apa adanya. Konsekuensinya kotak deteksi
 * (`bounding_boxes`) dan `confidence` tidak tersedia — keduanya hanya dikirim
 * D2.
 *
 * Dipakai halaman Live View dan galeri Snapshot Pelanggaran, jadi komponennya
 * berada di domain detection-history.
 */
export function SnapshotDialog({ detection, onClose }: SnapshotDialogProps) {
  return (
    <Dialog open={detection !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-[760px]">
        <DialogHeader>
          <DialogTitle>
            {detection ? `Snapshot ${detection.event_code}` : "Snapshot pelanggaran"}
          </DialogTitle>
          <DialogDescription>
            {detection
              ? `${detection.type_label} · ${detection.zone.name}`
              : "Memuat detail deteksi…"}
          </DialogDescription>
        </DialogHeader>

        {detection && (
          <>
            <SnapshotImage detection={detection} />

            <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-xs sm:grid-cols-4">
              <Info
                label="Waktu"
                value={`${formatDateTimeSeconds(detection.detected_at)} WIB`}
              />
              <Info label="Jenis" value={detection.type_label} />
              <Info
                label="Zona"
                value={`${detection.zone.name}${detection.zone.type_label ? ` · ${detection.zone.type_label}` : ""}`}
              />
              <Info label="Kamera" value={detection.camera.name || detection.camera.code} />
            </dl>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

/**
 * Gambar snapshot.
 *
 * Foto diambil dari path yang disimpan backend (nanti: object MinIO), jadi
 * seluruh isi foto ditampilkan tanpa dipotong. URL-nya bisa kedaluwarsa atau
 * belum tersedia di data demo, karena itu kegagalan muat gambar jatuh ke
 * placeholder aset lokal, bukan ikon rusak.
 */
function SnapshotImage({ detection }: { detection: Detection }) {
  const { src, onError, isPlaceholder } = useSnapshotSrc(detection.snapshot_url);

  return (
    <div className="relative aspect-video w-full overflow-hidden rounded-xl bg-brand-navy">
      {/* eslint-disable-next-line @next/next/no-img-element -- URL signed dari backend, domain dinamis */}
      <img
        src={src}
        alt={`Snapshot ${detection.event_code}`}
        className="size-full object-contain"
        onError={onError}
      />
      {isPlaceholder && (
        <div className="absolute inset-0 flex items-end justify-center gap-1.5 bg-black/35 pb-3 text-white/80">
          <ImageOff className="size-3.5" />
          <p className="text-xs">Snapshot tidak tersedia</p>
        </div>
      )}
    </div>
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
