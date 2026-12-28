"use client";

import { Maximize2, VideoOff } from "lucide-react";

import type { Camera } from "@/features/cctv/types";
import { cameraDisplayName } from "@/features/live-view/utils";
import { cn } from "@/lib/utils";

type CameraFeedProps = {
  camera: Camera;
  /** Tampilkan tombol perbesar (mode grid 4×2). */
  onExpand?: () => void;
  className?: string;
};

/**
 * Satu tile kamera pada grid Live View.
 *
 * C5 `GET /cameras/{id}/stream` dibatalkan mentor, jadi tile tidak memutar
 * apa pun: hanya kotak putus-putus dengan nama kamera. Tanpa snapshot dan
 * tanpa label LIVE.
 */
export function CameraFeed({ camera, onExpand, className }: CameraFeedProps) {
  return (
    <div
      className={cn(
        "group/feed relative isolate overflow-hidden rounded-[10px] border border-dashed border-border bg-muted/40 text-muted-foreground",
        className,
      )}
    >
      <div className="absolute inset-0 flex flex-col items-center justify-center gap-1.5 px-4 text-center">
        <VideoOff className="size-5 opacity-60" aria-hidden />
        <span className="text-xs">Slot kosong</span>
      </div>

      <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between gap-2 p-3">
        <span className="truncate rounded-md bg-background/70 px-2 py-1 text-xs font-medium text-foreground backdrop-blur-sm">
          {cameraDisplayName(camera)}
        </span>
      </div>

      {onExpand && (
        <button
          type="button"
          onClick={onExpand}
          aria-label={`Tampilkan ${camera.code} satu layar`}
          className="absolute right-3 bottom-3 rounded-md bg-background/70 p-1.5 text-foreground opacity-0 backdrop-blur-sm transition-opacity group-hover/feed:opacity-100 focus-visible:opacity-100 focus-visible:outline-none"
        >
          <Maximize2 className="size-3.5" />
        </button>
      )}
    </div>
  );
}
