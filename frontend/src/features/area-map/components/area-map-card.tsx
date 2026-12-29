"use client";

import { ChartScatter } from "lucide-react";
import { useState } from "react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { LiveSelect, type LiveMode } from "@/components/shared/live-select";
import { Skeleton } from "@/components/ui/skeleton";
import { useAreaMap } from "@/features/area-map/hooks/use-area-map";
import { useFloorPlanSrc } from "@/features/area-map/hooks/use-floorplan-src";
import type { AreaMapData, AreaZone, RiskThresholds } from "@/features/area-map/types";
import {
  asRectangle,
  centroidPercent,
  getRiskLevel,
  RISK_COLOR,
  RISK_PERCENT_CLASS,
} from "@/features/area-map/utils";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

// Sudut kotak zona di dalam SVG (satuan viewBox denah), kira-kira 3 px saat denah 288 px.
const ZONE_RADIUS = 12;

type ZoneHoverProps = {
  zones: AreaZone[];
  thresholds: RiskThresholds;
  activeId: number | null;
  onActiveChange: (id: number | null) => void;
};

/** Badge nomor zona di tengah bentuk denah. */
function NumberBadge({ zone, thresholds }: { zone: AreaZone; thresholds: RiskThresholds }) {
  return (
    <span
      className="flex size-4 shrink-0 items-center justify-center rounded-full text-[9px] leading-none font-semibold text-white"
      style={{ background: RISK_COLOR[getRiskLevel(zone.percent, thresholds)] }}
    >
      {zone.id}
    </span>
  );
}

type FloorPlanProps = ZoneHoverProps & { floorPlan: AreaMapData["floorPlan"] };

/**
 * Denah + overlay zona.
 *
 * Zona digambar sebagai SVG memakai polygon dari kontrak (`shape.points`), bukan
 * kotak hasil perkiraan. Polygon yang berupa persegi panjang digambar sebagai
 * `<rect>` agar sudutnya membulat seperti Figma; bentuk lain tetap `<polygon>`.
 * Badge nomor sengaja tetap HTML supaya ukurannya tidak ikut membesar di layar lebar.
 */
function FloorPlan({ zones, thresholds, activeId, onActiveChange, floorPlan }: FloorPlanProps) {
  const { src, onError } = useFloorPlanSrc(floorPlan.imageUrl);

  return (
    <div
      className={cn(
        "relative w-full max-w-[18rem] self-center overflow-hidden rounded-lg border bg-white",
        "justify-self-center sm:justify-self-start",
      )}
      style={{ aspectRatio: `${floorPlan.width} / ${floorPlan.height}` }}
    >
      {/*
        `floor_plan.image_url` datang dari database dan bisa menunjuk ke CDN
        (mis. https://cdn.contoh.id/...). `next/image` menolak host yang tidak
        terdaftar di `next.config.ts` saat render, jadi denah memakai <img>
        biasa: asal gambarnya tidak lagi bergantung pada build config.
        Bila CDN tidak bisa dijangkau, `onError` menggantinya dengan denah lokal.
      */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={src}
        alt="Denah parkir"
        draggable={false}
        loading="eager"
        onError={onError}
        className="absolute inset-0 size-full object-fill select-none"
      />

      <svg
        viewBox={`0 0 ${floorPlan.width} ${floorPlan.height}`}
        aria-hidden
        className="absolute inset-0 size-full"
      >
        {zones.map((zone) => {
          const color = RISK_COLOR[getRiskLevel(zone.percent, thresholds)];
          const active = activeId === zone.id;
          const rect = asRectangle(zone.points);

          const shape = {
            fill: color,
            fillOpacity: active ? 0.3 : 0.15,
            stroke: color,
            strokeWidth: active ? 2 : 1,
            vectorEffect: "non-scaling-stroke" as const,
            className: "cursor-pointer transition-[fill-opacity]",
            onMouseEnter: () => onActiveChange(zone.id),
            onMouseLeave: () => onActiveChange(null),
            onClick: () => onActiveChange(zone.id),
          };

          return rect ? (
            <rect
              key={zone.id}
              x={rect.x * floorPlan.width}
              y={rect.y * floorPlan.height}
              width={rect.width * floorPlan.width}
              height={rect.height * floorPlan.height}
              rx={ZONE_RADIUS}
              {...shape}
            >
              <title>{`${zone.name} · ${zone.percent}%`}</title>
            </rect>
          ) : (
            <polygon
              key={zone.id}
              points={zone.points
                .map(([x, y]) => `${x * floorPlan.width},${y * floorPlan.height}`)
                .join(" ")}
              {...shape}
            >
              <title>{`${zone.name} · ${zone.percent}%`}</title>
            </polygon>
          );
        })}
      </svg>

      {/* Badge nomor di titik tengah tiap zona */}
      {zones.map((zone) => {
        const center = centroidPercent(zone.points);

        return (
          <span
            key={zone.id}
            className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2"
            style={{ left: `${center.x}%`, top: `${center.y}%` }}
          >
            <NumberBadge zone={zone} thresholds={thresholds} />
          </span>
        );
      })}
    </div>
  );
}

function ZoneList({ zones, thresholds, activeId, onActiveChange }: ZoneHoverProps) {
  return (
    <div className="flex min-w-0 flex-col">
      <div className="mb-1 flex items-center justify-between px-1.5 text-xs text-muted-foreground">
        <span>Zona</span>
        <span>Okupansi</span>
      </div>

      {/* justify-between: baris tersebar rata dari atas sampai dasar, mengikuti tinggi denah */}
      <ul className="flex flex-1 flex-col justify-between">
        {zones.map((zone) => {
          const level = getRiskLevel(zone.percent, thresholds);

          return (
            <li
              key={zone.id}
              onMouseEnter={() => onActiveChange(zone.id)}
              onMouseLeave={() => onActiveChange(null)}
              className={cn(
                "flex items-center gap-2 rounded-md px-1.5 py-1.5 transition-colors",
                activeId === zone.id && "bg-muted",
              )}
            >
              <NumberBadge zone={zone} thresholds={thresholds} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-brand-navy">{zone.name}</p>
                <p className="text-xs text-muted-foreground tabular-nums">
                  {formatNumber(zone.occupancy)}/{formatNumber(zone.capacity)} orang
                </p>
              </div>
              <span
                className={cn(
                  "shrink-0 text-xs font-semibold tabular-nums",
                  RISK_PERCENT_CLASS[level],
                )}
              >
                {zone.percent}%
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function AreaMapBody({ data }: { data: AreaMapData }) {
  const [activeId, setActiveId] = useState<number | null>(null);

  const shared = {
    zones: data.zones,
    thresholds: data.thresholds,
    activeId,
    onActiveChange: setActiveId,
  };

  return (
    <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 sm:grid-cols-[minmax(0,18rem)_minmax(0,1fr)]">
      <FloorPlan {...shared} floorPlan={data.floorPlan} />
      <ZoneList {...shared} />
    </div>
  );
}

export function AreaMapCard() {
  const [mode, setMode] = useState<LiveMode>("live");
  const { data, isError, error } = useAreaMap({ live: mode === "live" });

  // Keterangan mengikuti Figma: "(Basement P1 · Live)".
  const meta = data ? `(${data.floor} · ${mode === "live" ? "Live" : "Jeda"})` : undefined;

  return (
    <DashboardCard
      title="Peta Area — Kepadatan"
      icon={ChartScatter}
      meta={meta}
      action={<LiveSelect value={mode} onChange={setMode} />}
      className="h-full"
      fillHeight
    >
      {isError && <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>}
      {!data && !isError && <Skeleton className="h-64 w-full" />}
      {data && <AreaMapBody data={data} />}
    </DashboardCard>
  );
}
