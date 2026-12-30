"use client";

import { ImageOff } from "lucide-react";
import { useState } from "react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
 * seluruh isi foto ditampilkan tanpa dipotong. URL-nya bisa kedaluwarsa,
 * karena itu kegagalan muat gambar ditangani di sini, bukan jadi ikon rusak.
 */
function SnapshotImage({ detection }: { detection: Detection }) {
  const [failed, setFailed] = useState(false);
  const showImage = Boolean(detection.snapshot_url) && !failed;
  // Ganti deteksi = coba muat ulang gambar, bukan mewarisi status gagal sebelumnya.
  const [lastId, setLastId] = useState(detection.id);
  if (lastId !== detection.id) {
    setLastId(detection.id);
    setFailed(false);
  }

  return (
    <div className="relative aspect-video w-full overflow-hidden rounded-xl bg-brand-navy">
      {showImage ? (
        // eslint-disable-next-line @next/next/no-img-element -- URL signed dari backend, domain dinamis
        <img
          src={detection.snapshot_url ?? ""}
          alt={`Snapshot ${detection.event_code}`}
          className="size-full object-contain"
          onError={() => setFailed(true)}
        />
      ) : (
        <div className="flex size-full flex-col items-center justify-center gap-2 text-white/60">
          <ImageOff className="size-6" />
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
