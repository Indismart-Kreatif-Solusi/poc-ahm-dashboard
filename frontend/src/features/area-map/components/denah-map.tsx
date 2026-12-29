"use client";

import { Video } from "lucide-react";

import { useFloorPlanSrc } from "@/features/area-map/hooks/use-floorplan-src";
import type { AreaMapData, AreaZone } from "@/features/area-map/types";
import {
  asRectangle,
  boundingBoxPercent,
  getRiskLevel,
  RISK_COLOR,
} from "@/features/area-map/utils";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Sudut kotak zona di dalam SVG (satuan viewBox denah), sama dengan kartu dashboard. */
const ZONE_RADIUS = 14;

/** Jarak label dari sudut kiri-atas kotak zona, mengikuti Figma (±1% ukuran denah). */
const LABEL_INSET = "1%";

type DenahMapProps = {
  data: AreaMapData;
  /** Zona yang sedang disorot (hover atau terpilih). */
  activeId: number | null;
  /** Zona pilihan filter area; zona lain diredupkan agar posisi tetap terbaca. */
  areaId?: number | null;
  onHover: (id: number | null) => void;
  onSelect: (id: number) => void;
  className?: string;
};

/**
 * Denah parkir + overlay zona + marker kamera.
 *
 * Semua koordinat berasal dari kontrak M1 dalam rentang 0–1, jadi overlay tetap
 * menempel pada gambar berapa pun ukuran layarnya: gambar memakai `object-fill`
 * dan SVG memakai `viewBox` yang sama dengan ukuran asli denah.
 *
 * Label zona dan marker kamera sengaja dirender sebagai HTML (bukan teks SVG)
 * supaya ukurannya tidak ikut membesar di layar lebar.
 */
export function DenahMap({
  data,
  activeId,
  areaId = null,
  onHover,
  onSelect,
  className,
}: DenahMapProps) {
  const { floorPlan, thresholds, zones, cameras } = data;
  const activeZone = zones.find((zone) => zone.id === activeId) ?? null;
  const { src: floorPlanSrc, onError: onFloorPlanError } = useFloorPlanSrc(floorPlan.imageUrl);

  return (
    <div className={cn("w-full", className)}>
      <div
        className="relative w-full overflow-hidden rounded-lg border bg-white"
        style={{ aspectRatio: `${floorPlan.width} / ${floorPlan.height}` }}
      >
      {/*
        Denah memakai <img> biasa, bukan `next/image`: `floorPlan.imageUrl`
        berasal dari database sehingga host-nya (CDN) tidak diketahui saat
        build dan akan ditolak `next/image` kalau tidak terdaftar di
        `next.config.ts`. `object-fill` menjaga koordinat zona tetap presisi.
      */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={floorPlanSrc}
        alt={`Denah parkir ${data.floor}`}
        draggable={false}
        onError={onFloorPlanError}
        className="absolute inset-0 size-full object-fill select-none"
      />

      {/* Overlay zona: garis putus-putus sesuai Figma */}
      <svg
        viewBox={`0 0 ${floorPlan.width} ${floorPlan.height}`}
        preserveAspectRatio="none"
        className="absolute inset-0 size-full"
        aria-hidden
      >
        {zones.map((zone) => {
          const color = RISK_COLOR[getRiskLevel(zone.percent, thresholds)];
          const active = zone.id === activeId;
          const dimmed = areaId !== null && zone.id !== areaId;
          const rect = asRectangle(zone.points);

          // Opasitas fill disamakan dengan hasil ukur Figma: ungu 237,232,248 dan
          // merah 251,229,230, yaitu sekitar 13% warna status di atas dasar putih.
          const shape = {
            fill: color,
            fillOpacity: dimmed ? 0.04 : active ? 0.24 : 0.13,
            stroke: color,
            strokeOpacity: dimmed ? 0.35 : 1,
            strokeWidth: active ? 2 : 1.5,
            strokeDasharray: "7 5",
            vectorEffect: "non-scaling-stroke" as const,
            className: "cursor-pointer transition-[fill-opacity]",
          };

          const points = zone.points
            .map(([x, y]) => `${x * floorPlan.width},${y * floorPlan.height}`)
            .join(" ");

          return rect ? (
            <rect
              key={zone.id}
              x={rect.x * floorPlan.width}
              y={rect.y * floorPlan.height}
              width={rect.width * floorPlan.width}
              height={rect.height * floorPlan.height}
              rx={ZONE_RADIUS}
              {...shape}
            />
          ) : (
            <polygon key={zone.id} points={points} {...shape} />
          );
        })}
      </svg>

      {/* Area klik/hover per zona (HTML, supaya bisa difokus dengan keyboard) */}
      {zones.map((zone) => {
        const box = boundingBoxPercent(zone.points);

        return (
          <button
            key={zone.id}
            type="button"
            aria-label={`${zone.name}: ${zone.occupancy} dari ${zone.capacity} orang, ${zone.percent}%`}
            onMouseEnter={() => onHover(zone.id)}
            onMouseLeave={() => onHover(null)}
            onFocus={() => onHover(zone.id)}
            onBlur={() => onHover(null)}
            onClick={() => onSelect(zone.id)}
            className="absolute cursor-pointer rounded-lg focus-visible:ring-3 focus-visible:ring-brand-ungu/40 focus-visible:outline-none"
            style={{
              left: `${box.left}%`,
              top: `${box.top}%`,
              width: `${box.width}%`,
              height: `${box.height}%`,
            }}
          />
        );
      })}

      {/* Label nama zona di sudut kiri atas bentuknya */}
      {zones.map((zone) => {
        const box = boundingBoxPercent(zone.points);
        const level = getRiskLevel(zone.percent, thresholds);
        const active = zone.id === activeId;
        const dimmed = areaId !== null && zone.id !== areaId;

        return (
          <span
            key={zone.id}
            className={cn(
              // Di layar kecil angka disembunyikan supaya label tidak saling menimpa;
              // nama zona tetap tampil di atas bentuknya.
              "pointer-events-none absolute flex items-baseline gap-1 rounded px-1.5 py-0.5 text-[10px] leading-tight font-semibold whitespace-nowrap text-white shadow-xs transition-opacity sm:gap-1.5 sm:rounded-md sm:px-2 sm:py-1 sm:text-xs sm:leading-4",
              dimmed ? "opacity-30" : active ? "opacity-100" : "opacity-95",
            )}
            style={{
              left: `calc(${box.left}% + ${LABEL_INSET})`,
              top: `calc(${box.top}% + ${LABEL_INSET})`,
              background: RISK_COLOR[level],
            }}
          >
            <span>{zone.name}</span>
            <span className="hidden font-medium tabular-nums opacity-90 sm:inline">
              {formatNumber(zone.occupancy)}/{formatNumber(zone.capacity)} · {zone.percent}%
            </span>
          </span>
        );
      })}

      {/* Marker kamera: navy untuk online, merah untuk offline */}
      {cameras.map((camera) => {
        const offline = camera.status === "offline";

        return (
          <span
            key={camera.id}
            className={cn(
              "pointer-events-none absolute flex -translate-x-1/2 -translate-y-1/2 items-center gap-0.5 rounded-full px-1 py-0.5 text-[9px] leading-none font-medium whitespace-nowrap text-white shadow-xs sm:gap-1 sm:px-2 sm:py-1 sm:text-[11px]",
              offline ? "bg-status-danger" : "bg-brand-navy",
            )}
            style={{ left: `${camera.position.x * 100}%`, top: `${camera.position.y * 100}%` }}
          >
            <Video className="size-2.5 shrink-0 sm:size-3" aria-hidden />
            {camera.code}
            {offline && <span className="opacity-90">· offline</span>}
          </span>
        );
      })}

      {/* Detail zona aktif: overlay di dalam peta untuk layar lebar */}
      {activeZone && (
        <ZoneDetail
          zone={activeZone}
          thresholds={thresholds}
          cameras={cameras}
          className="pointer-events-none absolute bottom-2 left-2 hidden max-w-[min(16rem,calc(100%-1rem))] bg-card/95 backdrop-blur sm:block"
        />
      )}
      </div>

      {/* Di layar kecil detail ditaruh di bawah denah supaya peta tidak tertutup */}
      {activeZone && (
        <ZoneDetail
          zone={activeZone}
          thresholds={thresholds}
          cameras={cameras}
          className="mt-2 bg-card sm:hidden"
        />
      )}
    </div>
  );
}

type ZoneDetailProps = {
  zone: AreaZone;
  thresholds: AreaMapData["thresholds"];
  cameras: AreaMapData["cameras"];
  className?: string;
};

function ZoneDetail({ zone, thresholds, cameras, className }: ZoneDetailProps) {
  const level = getRiskLevel(zone.percent, thresholds);
  const zoneCameras = cameras.filter((camera) => camera.zoneId === zone.id);

  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "rounded-lg px-3 py-2 text-xs shadow-lg ring-1 ring-foreground/10",
        className,
      )}
    >
      <p className="font-semibold text-brand-navy">{zone.name}</p>
      <p className="mt-0.5 text-muted-foreground tabular-nums">
        {formatNumber(zone.occupancy)} / {formatNumber(zone.capacity)} orang ·{" "}
        <span style={{ color: RISK_COLOR[level] }} className="font-semibold">
          {zone.percent}%
        </span>
      </p>
      {zoneCameras.length > 0 && (
        <p className="mt-1 text-[11px] text-muted-foreground">
          {zoneCameras.map((camera) => camera.code).join(", ")}
        </p>
      )}
    </div>
  );
}
