"use client";

import { useState } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { DenahCard } from "@/features/area-map/components/denah-card";
import { SummaryCard } from "@/features/area-map/components/summary-card";
import { ZoneListCard } from "@/features/area-map/components/zone-list-card";
import { useAreaMap } from "@/features/area-map/hooks/use-area-map";
import { RISK_THRESHOLDS } from "@/features/area-map/utils";
import { useAreaFilter } from "@/features/dashboard/components/area-filter-provider";
import { CardError } from "@/features/live-view/components/card-error";
import { useOccupancySummary } from "@/features/occupancy/hooks/use-occupancy-summary";
import { useOccupancyZones } from "@/features/occupancy/hooks/use-occupancy-zones";

/**
 * Isi halaman Peta Area.
 *
 * Tiga endpoint sesuai task #40:
 * - **M1** `/map` — denah, overlay zona, marker kamera
 * - **O2** `/occupancy/zones` — daftar zona (isi/kapasitas, kamera per zona)
 * - **O1** `/occupancy/summary` — ringkasan orang di area & kamera online
 *
 * Zona yang disorot (hover di denah/daftar, atau diklik) disimpan di sini supaya
 * denah dan daftar selalu menunjuk zona yang sama.
 */
export function AreaMapPage() {
  const { areaId } = useAreaFilter();
  const [hoveredId, setHoveredId] = useState<number | null>(null);
  const [pinnedId, setPinnedId] = useState<number | null>(null);

  const map = useAreaMap();
  const zones = useOccupancyZones({ period: "live" });
  const summary = useOccupancySummary({ period: "live" });

  const activeId = hoveredId ?? pinnedId;
  const onHover = (id: number | null) => setHoveredId(id);
  const onSelect = (id: number) => setPinnedId((current) => (current === id ? null : id));

  // Filter area menyaring daftar zona; denah tetap menampilkan semua zona
  // (yang tidak dipilih diredupkan) supaya posisi relatif tetap terbaca.
  const visibleZones =
    zones.data?.filter((zone) => areaId === null || zone.zone.id === areaId) ?? [];

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_23.5rem]">
      {map.isError ? (
        <div className="rounded-xl bg-card p-4 ring-1 ring-foreground/10">
          <CardError error={map.error} onRetry={() => map.refetch()} />
        </div>
      ) : map.data ? (
        <DenahCard
          data={map.data}
          activeId={activeId}
          areaId={areaId}
          onHover={onHover}
          onSelect={onSelect}
        />
      ) : (
        <Skeleton className="aspect-[1201/1101] w-full rounded-xl" />
      )}

      <div className="flex min-w-0 flex-col gap-4">
        {zones.isError ? (
          <div className="rounded-xl bg-card p-4 ring-1 ring-foreground/10">
            <CardError error={zones.error} onRetry={() => zones.refetch()} />
          </div>
        ) : zones.data ? (
          <ZoneListCard
            zones={visibleZones}
            thresholds={map.data?.thresholds ?? RISK_THRESHOLDS}
            activeId={activeId}
            onHover={onHover}
            onSelect={onSelect}
          />
        ) : (
          <Skeleton className="h-80 w-full rounded-xl" />
        )}

        {summary.isError ? (
          <div className="rounded-xl bg-card p-4 ring-1 ring-foreground/10">
            <CardError error={summary.error} onRetry={() => summary.refetch()} />
          </div>
        ) : summary.data ? (
          <SummaryCard summary={summary.data} />
        ) : (
          <Skeleton className="h-40 w-full rounded-xl" />
        )}
      </div>
    </div>
  );
}
