"use client";

import { useEffect, useRef, useState } from "react";
import type HlsType from "hls.js";
import { LoaderCircle, RefreshCw, TriangleAlert } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

type PlayerStatus = "loading" | "playing" | "error";

type HlsPlayerProps = {
  src: string;
  className?: string;
  onStatusChange?: (status: PlayerStatus) => void;
};

export function HlsPlayer({ src, className, onStatusChange }: HlsPlayerProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [status, setStatus] = useState<PlayerStatus>("loading");
  const [errorMessage, setErrorMessage] = useState("");
  const [attempt, setAttempt] = useState(0);
  const onStatusChangeRef = useRef(onStatusChange);

  useEffect(() => {
    onStatusChangeRef.current = onStatusChange;
  });

  useEffect(() => {
    onStatusChangeRef.current?.(status);
  }, [status]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    let hls: HlsType | null = null;
    let cancelled = false;

    const fail = (message: string) => {
      if (cancelled) return;
      setErrorMessage(message);
      setStatus("error");
    };
    const handlePlaying = () => {
      if (!cancelled) setStatus("playing");
    };
    const handleNativeError = () => fail("Stream tidak bisa diputar");

    video.addEventListener("playing", handlePlaying);

    (async () => {
      const { default: Hls } = await import("hls.js");
      if (cancelled) return;

      if (Hls.isSupported()) {
        const instance = new Hls({
          lowLatencyMode: true,
          backBufferLength: 30,
          liveSyncDurationCount: 3,
        });
        hls = instance;
        let mediaRecoveries = 0;

        instance.on(Hls.Events.MANIFEST_PARSED, () => {
          video.play().catch(() => {
          });
        });
        instance.on(Hls.Events.ERROR, (_event, data) => {
          if (!data.fatal) return;
          if (data.type === Hls.ErrorTypes.MEDIA_ERROR && mediaRecoveries < 2) {
            mediaRecoveries += 1;
            instance.recoverMediaError();
            return;
          }
          instance.destroy();
          hls = null;
          fail(
            data.type === Hls.ErrorTypes.NETWORK_ERROR
              ? "Stream tidak bisa dimuat"
              : "Gagal memutar stream",
          );
        });

        instance.loadSource(src);
        instance.attachMedia(video);
      } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
        video.addEventListener("error", handleNativeError);
        video.src = src;
        video.play().catch(() => {});
      } else {
        fail("Browser tidak mendukung pemutaran HLS");
      }
    })().catch(() => fail("Gagal memuat pemutar video"));

    return () => {
      cancelled = true;
      video.removeEventListener("playing", handlePlaying);
      video.removeEventListener("error", handleNativeError);
      hls?.destroy();
      video.removeAttribute("src");
      video.load();
    };
  }, [src, attempt]);

  const retry = () => {
    setStatus("loading");
    setAttempt((n) => n + 1);
  };

  return (
    <div className={cn("relative size-full bg-[#14151d]", className)}>
      <video
        ref={videoRef}
        className="size-full object-cover"
        muted
        autoPlay
        playsInline
        disablePictureInPicture
      />

      {status === "loading" && (
        <div className="absolute inset-0 flex items-center justify-center">
          <LoaderCircle className="size-6 animate-spin text-white/60" aria-label="Memuat stream" />
        </div>
      )}

      {status === "error" && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-[#14151d]/90 text-center text-white">
          <TriangleAlert className="size-5 text-status-warning" />
          <p className="text-xs text-white/80">{errorMessage}</p>
          <Button
            size="xs"
            variant="outline"
            onClick={retry}
            className="border-white/20 bg-transparent text-white hover:bg-white/10 hover:text-white"
          >
            <RefreshCw /> Coba lagi
          </Button>
        </div>
      )}
    </div>
  );
}
