"use client";

import {
  ChevronLeft,
  ChevronRight,
  Expand,
  LayoutGrid,
  Square,
  Video,
  VideoOff,
} from "lucide-react";
import { useRef, useState } from "react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Camera } from "@/features/cctv/types";
import { CameraFeed } from "@/features/live-view/components/camera-feed";
import { CardError } from "@/features/live-view/components/card-error";
import { cn } from "@/lib/utils";

type Layout = "grid" | "single";
/** Grid 4 baris × 2 kolom = 8 kamera per halaman. */
const PER_PAGE = 8;

// 2 kolom (1 kolom di HP), 4 baris. Tile memakai ukuran Figma 533×395.
const GRID_CLASS = "grid grid-cols-1 gap-3 sm:grid-cols-2";
const TILE_CLASS = "aspect-[533/395] w-full";

type CameraGridCardProps = {
  cameras: Camera[] | undefined;
  error: Error | null;
  onRetry: () => void;
  className?: string;
};

/** Card "Live View Kamera": grid 4×2 atau 1 layar. Data dari C1 `GET /cameras`. */
export function CameraGridCard({ cameras, error, onRetry, className }: CameraGridCardProps) {
  const [layout, setLayout] = useState<Layout>("grid");
  const [page, setPage] = useState(0);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const viewportRef = useRef<HTMLDivElement>(null);

  // Kamera online tampil lebih dulu
  const list = [...(cameras ?? [])].sort(
    (a, b) => Number(b.status === "online") - Number(a.status === "online") || a.id - b.id,
  );
  const online = list.filter((camera) => camera.status === "online").length;
  const pageCount = Math.max(1, Math.ceil(list.length / PER_PAGE));
  const safePage = Math.min(page, pageCount - 1);
  const pageItems = list.slice(safePage * PER_PAGE, safePage * PER_PAGE + PER_PAGE);
  const selected = list.find((camera) => camera.id === selectedId) ?? list[0];
  const selectedIndex = selected ? list.indexOf(selected) : -1;

  const shown = layout === "grid" ? pageItems.length : selected ? 1 : 0;
  const description = cameras
    ? `(${shown} dari ${list.length} kamera · ${online} online)`
    : undefined;

  const showSingle = (cameraId: number) => {
    setSelectedId(cameraId);
    setLayout("single");
  };

  const stepCamera = (delta: number) => {
    if (!list.length) return;
    setSelectedId(list[(selectedIndex + delta + list.length) % list.length].id);
  };

  const toggleFullscreen = () => {
    const el = viewportRef.current;
    if (!el) return;
    if (document.fullscreenElement) void document.exitFullscreen();
    else void el.requestFullscreen?.();
  };

  const canPage = layout === "grid" ? pageCount > 1 : list.length > 1;
  const prevDisabled = layout === "grid" ? safePage === 0 : !canPage;
  const nextDisabled = layout === "grid" ? safePage >= pageCount - 1 : !canPage;

  return (
    <DashboardCard
      title="Live View Kamera"
      icon={Video}
      description={description}
      className={className}
      action={
        <>
          {/* Navigasi hanya muncul kalau kamera lebih dari 8 (grid) atau lebih dari 1 (1 layar) */}
          {canPage && (
            <div className="flex items-center gap-0.5">
              <Button
                size="icon-xs"
                variant="ghost"
                aria-label={layout === "grid" ? "Halaman sebelumnya" : "Kamera sebelumnya"}
                disabled={prevDisabled}
                onClick={() => (layout === "grid" ? setPage(safePage - 1) : stepCamera(-1))}
              >
                <ChevronLeft />
              </Button>
              {layout === "grid" && (
                <span className="text-xs text-muted-foreground tabular-nums">
                  {safePage + 1}/{pageCount}
                </span>
              )}
              <Button
                size="icon-xs"
                variant="ghost"
                aria-label={layout === "grid" ? "Halaman berikutnya" : "Kamera berikutnya"}
                disabled={nextDisabled}
                onClick={() => (layout === "grid" ? setPage(safePage + 1) : stepCamera(1))}
              >
                <ChevronRight />
              </Button>
            </div>
          )}
          <div
            role="radiogroup"
            aria-label="Tata letak"
            className="flex gap-0.5 rounded-lg bg-muted p-[3px]"
          >
            <LayoutButton
              active={layout === "grid"}
              onClick={() => setLayout("grid")}
              icon={<LayoutGrid />}
              label="4×2"
            />
            <LayoutButton
              active={layout === "single"}
              onClick={() => setLayout("single")}
              icon={<Square />}
              label="1 layar"
            />
          </div>
          <Button
            size="icon-xs"
            variant="ghost"
            aria-label="Layar penuh"
            onClick={toggleFullscreen}
            disabled={!list.length}
          >
            <Expand />
          </Button>
        </>
      }
    >
      {error && !cameras ? (
        <CardError error={error} onRetry={onRetry} />
      ) : !cameras ? (
        <div className={GRID_CLASS}>
          {Array.from({ length: PER_PAGE }, (_, i) => (
            <Skeleton key={i} className={cn(TILE_CLASS, "rounded-[10px]")} />
          ))}
        </div>
      ) : (
        <div
          ref={viewportRef}
          className="[&:fullscreen]:flex [&:fullscreen]:flex-col [&:fullscreen]:justify-center [&:fullscreen]:bg-black [&:fullscreen]:p-3"
        >
          {layout === "grid" ? (
            <div className={GRID_CLASS}>
              {pageItems.map((camera) => (
                <CameraFeed
                  key={camera.id}
                  camera={camera}
                  className={TILE_CLASS}
                  onExpand={() => showSingle(camera.id)}
                />
              ))}
              {/* Grid selalu 4×2: slot yang belum ada kameranya tetap tampil sebagai slot kosong */}
              {Array.from({ length: PER_PAGE - pageItems.length }, (_, i) => (
                <EmptySlot key={`empty-${i}`} />
              ))}
            </div>
          ) : selected ? (
            <CameraFeed key={selected.id} camera={selected} className="aspect-[1080/813] w-full" />
          ) : (
            <EmptySlot className="aspect-[1080/813]" />
          )}
        </div>
      )}
    </DashboardCard>
  );
}

function EmptySlot({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        TILE_CLASS,
        "flex flex-col items-center justify-center gap-1.5 rounded-[10px] border border-dashed border-border bg-muted/40 text-muted-foreground",
        className,
      )}
    >
      <VideoOff className="size-5 opacity-60" aria-hidden />
      <span className="text-xs">Slot kosong</span>
    </div>
  );
}

function LayoutButton({
  active,
  onClick,
  icon,
  label,
}: {
  active: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  label: string;
}) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={active}
      onClick={onClick}
      className={cn(
        "flex h-[21px] items-center gap-1 rounded-md px-2 text-xs font-medium transition-colors [&_svg]:size-3.5",
        active
          ? "bg-card text-foreground shadow-xs"
          : "text-muted-foreground hover:text-foreground",
      )}
    >
      {icon}
      {label}
    </button>
  );
}
