"use client";

import { Map as MapIcon } from "lucide-react";
import Image from "next/image";
import { useState } from "react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { useCardExpand } from "@/components/shared/expandable-card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAreaMap } from "@/features/area-map/hooks/use-area-map";
import type { AreaZone } from "@/features/area-map/types";
import { getRiskLevel, RISK_COLOR, RISK_PERCENT_CLASS } from "@/features/area-map/utils";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

const FLOORPLAN_SRC = "/images/floorplan-basement-p1.jpg";

type ZoneHoverProps = {
  zones: AreaZone[];
  activeId: number | null;
  onActiveChange: (id: number | null) => void;
  expanded: boolean;
};

function NumberBadge({ zone, className }: { zone: AreaZone; className?: string }) {
  return (
    <span
      className={cn(
        "flex size-5 shrink-0 items-center justify-center rounded-full text-[10px] leading-none font-semibold text-white",
        className,
      )}
      style={{ background: RISK_COLOR[getRiskLevel(zone.percent)] }}
    >
      {zone.id}
    </span>
  );
}

function FloorPlan({ zones, activeId, onActiveChange, expanded }: ZoneHoverProps) {
  return (
    <div
      className={cn(
        // aspect-[286/261]: rasio kotak denah di Figma, dipakai sebagai tinggi minimum
        "relative aspect-[286/261] overflow-hidden rounded-lg border bg-white",
        expanded
          ? "w-full lg:h-[calc(var(--expanded-card-h)_-_7rem)] lg:min-h-72 lg:w-auto"
          : // sm ke atas: kotak meregang sampai dasar kartu seperti Figma
            "w-full sm:self-stretch",
      )}
    >
      {/* Gambar mengisi penuh kotak, jadi kotak zona (persen) selalu pas di atas denah */}
      <Image
        src={FLOORPLAN_SRC}
        alt="Denah parkir Basement P1"
        fill
        sizes="(min-width: 1536px) 320px, (min-width: 640px) 50vw, 100vw"
        draggable={false}
        loading="eager"
        className="object-fill select-none"
      />

      {/* Satu kotak per zona (posisi dalam persen). Badge di dalamnya otomatis di tengah. */}
      {zones.map((zone) => {
        const color = RISK_COLOR[getRiskLevel(zone.percent)];
        const active = activeId === zone.id;

        return (
          <div
            key={zone.id}
            title={`${zone.name} · ${zone.percent}%`}
            onMouseEnter={() => onActiveChange(zone.id)}
            onMouseLeave={() => onActiveChange(null)}
            className="absolute flex cursor-pointer items-center justify-center rounded-[3px] border-solid transition-colors"
            style={{
              left: `${zone.bounds.x}%`,
              top: `${zone.bounds.y}%`,
              width: `${zone.bounds.width}%`,
              height: `${zone.bounds.height}%`,
              borderColor: color,
              borderWidth: active ? 2 : 1,
              backgroundColor: `color-mix(in srgb, ${color} ${active ? 35 : 18}%, transparent)`,
            }}
          >
            <NumberBadge
              zone={zone}
              className={cn(
                "shadow-sm ring-2 ring-white",
                expanded ? "size-6 text-xs" : "size-4 text-[9px]",
              )}
            />
          </div>
        );
      })}
    </div>
  );
}

function ZoneList({ zones, activeId, onActiveChange, expanded }: ZoneHoverProps) {
  return (
    <div className="flex min-w-0 flex-col">
      <div className="mb-1 flex items-center justify-between px-1.5 text-xs text-muted-foreground">
        <span>Zona</span>
        <span>Okupansi</span>
      </div>

      {/* justify-between: baris tersebar rata dari atas sampai dasar, mengikuti tinggi denah */}
      <ul className={cn("flex flex-1 flex-col", expanded ? "justify-around" : "justify-between")}>
        {zones.map((zone) => {
          const level = getRiskLevel(zone.percent);

          return (
            <li
              key={zone.id}
              onMouseEnter={() => onActiveChange(zone.id)}
              onMouseLeave={() => onActiveChange(null)}
              className={cn(
                "flex items-center rounded-md px-1.5 transition-colors",
                expanded ? "gap-3 py-3" : "gap-2 py-1.5",
                activeId === zone.id && "bg-muted",
              )}
            >
              <NumberBadge zone={zone} className={expanded ? "size-6 text-xs" : undefined} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-brand-navy">{zone.name}</p>
                <p className="text-xs text-muted-foreground tabular-nums">
                  {formatNumber(zone.occupancy)}/{formatNumber(zone.capacity)} orang
                </p>
              </div>
              <span
                className={cn(
                  "shrink-0 text-xs font-semibold tabular-nums",
                  expanded && "text-base",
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

function AreaMapBody({ zones }: { zones: AreaZone[] }) {
  const [activeId, setActiveId] = useState<number | null>(null);
  const { expanded } = useCardExpand();

  const shared = { zones, activeId, onActiveChange: setActiveId, expanded };

  return (
    <div
      className={cn(
        "grid grid-cols-1",
        expanded
          ? "flex-1 items-center gap-6 lg:grid-cols-[auto_minmax(0,26rem)] lg:justify-center lg:gap-10"
          : "flex-1 gap-4 sm:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]",
      )}
    >
      <FloorPlan {...shared} />
      <ZoneList {...shared} />
    </div>
  );
}

export function AreaMapCard() {
  const { data, isError, error } = useAreaMap();

  const meta = data ? `(${data.floor} · live)` : undefined;

  return (
    <DashboardCard
      title="Peta Area — Kepadatan"
      icon={MapIcon}
      meta={meta}
      className="h-full"
      fillHeight
    >
      {isError && <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>}
      {!data && !isError && <Skeleton className="h-64 w-full" />}
      {data && <AreaMapBody zones={data.zones} />}
    </DashboardCard>
  );
}