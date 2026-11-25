"use client";

import { LoaderCircle, Maximize2, RefreshCw, VideoOff } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { useCameraStream } from "@/features/cctv/hooks/use-camera-stream";
import type { Camera } from "@/features/cctv/types";
import { HlsPlayer } from "@/features/live-view/components/hls-player";
import { cameraDisplayName } from "@/features/live-view/utils";
import { formatClock } from "@/lib/format";
import { cn } from "@/lib/utils";

type CameraFeedProps = {
  camera: Camera;
  /** Tampilkan tombol perbesar (mode grid 4×2). */
  onExpand?: () => void;
  className?: string;
};

const ghostOnDark = "border-white/20 bg-transparent text-white hover:bg-white/10 hover:text-white";

/**
 * Satu tile video kamera. URL diambil dari C5 `GET /cameras/{id}/stream`
 * lalu diputar dengan hls.js. Kamera offline/nonaktif tidak meminta stream.
 */
export function CameraFeed({ camera, onExpand, className }: CameraFeedProps) {
  const canStream = camera.is_active && camera.status === "online";
  const [isLive, setIsLive] = useState(false);
  const stream = useCameraStream(camera.id, canStream);

  let body: React.ReactNode;

  if (!canStream) {
    body = (
      <Placeholder icon={<VideoOff className="size-6 text-white/50" />}>
        <p className="text-xs font-medium text-white/80">
          {camera.is_active ? "Kamera offline" : "Kamera nonaktif"}
        </p>
        {camera.last_seen_at && (
          <p className="text-xs text-white/50">
            Terakhir terlihat {formatClock(camera.last_seen_at)} WIB
          </p>
        )}
      </Placeholder>
    );
  } else if (stream.isError) {
    body = (
      <Placeholder icon={<VideoOff className="size-6 text-white/50" />}>
        <p className="text-xs text-white/80">{stream.error.message}</p>
        <Button
          size="xs"
          variant="outline"
          onClick={() => stream.refetch()}
          className={ghostOnDark}
        >
          <RefreshCw /> Coba lagi
        </Button>
      </Placeholder>
    );
  } else if (!stream.data) {
    body = (
      <Placeholder icon={<LoaderCircle className="size-6 animate-spin text-white/60" />}>
        <p className="text-xs text-white/60">Menyiapkan stream…</p>
      </Placeholder>
    );
  } else if (stream.data.protocol !== "hls") {
    body = (
      <Placeholder icon={<VideoOff className="size-6 text-white/50" />}>
        <p className="text-xs text-white/80">
          Protokol {stream.data.protocol.toUpperCase()} belum didukung
        </p>
      </Placeholder>
    );
  } else {
    body = (
      <HlsPlayer
        key={stream.data.playback_url}
        src={stream.data.playback_url}
        onStatusChange={(status) => setIsLive(status === "playing")}
      />
    );
  }

  return (
    <div
      className={cn(
        "group/feed relative isolate overflow-hidden rounded-[10px] bg-[#14151d]",
        className,
      )}
    >
      {body}

      <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between gap-2 p-3">
        <span className="truncate rounded-md bg-black/55 px-2 py-1 text-xs font-medium text-white backdrop-blur-sm">
          {cameraDisplayName(camera)}
        </span>
        {canStream && isLive && (
          <span className="flex items-center gap-1.5 rounded-md bg-black/55 px-2 py-1 text-[11px] font-semibold tracking-wide text-white backdrop-blur-sm">
            <span className="size-1.5 animate-pulse rounded-full bg-status-danger" />
            LIVE
          </span>
        )}
      </div>

      {onExpand && (
        <button
          type="button"
          onClick={onExpand}
          aria-label={`Tampilkan ${camera.code} satu layar`}
          className="absolute right-3 bottom-3 rounded-md bg-black/55 p-1.5 text-white opacity-0 backdrop-blur-sm transition-opacity group-hover/feed:opacity-100 focus-visible:opacity-100 focus-visible:outline-none"
        >
          <Maximize2 className="size-3.5" />
        </button>
      )}
    </div>
  );
}

function Placeholder({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 px-4 text-center">
      {icon}
      {children}
    </div>
  );
}
