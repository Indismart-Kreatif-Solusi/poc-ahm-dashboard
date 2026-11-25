"use client";

import { Expand, Map as MapIcon } from "lucide-react";
import { useState } from "react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { DenahMap } from "@/features/area-map/components/denah-map";
import { MapLegend } from "@/features/area-map/components/map-legend";
import type { AreaMapData } from "@/features/area-map/types";
import { formatClock } from "@/lib/format";

type DenahCardProps = {
  data: AreaMapData;
  activeId: number | null;
  areaId: number | null;
  onHover: (id: number | null) => void;
  onSelect: (id: number) => void;
};

/**
 * Kartu denah: header (judul, keterangan, legend, tombol perbesar) + peta.
 *
 * Legend ditaruh di kanan header pada layar lebar. Di layar kecil legend pindah
 * ke atas denah: kalau tetap di header, kolom judul ikut terjepit sampai
 * keterangan pecah satu kata per baris.
 *
 * Tombol perbesar membuka ulang peta yang sama di dialog lebar, berguna untuk
 * membaca label zona di layar kecil.
 */
export function DenahCard({ data, activeId, areaId, onHover, onSelect }: DenahCardProps) {
  const [expanded, setExpanded] = useState(false);

  const mapProps = { data, activeId, areaId, onHover, onSelect };

  return (
    <>
      <DashboardCard
        title="Denah Parkir"
        icon={MapIcon}
        description={`(ukuran asli floor plan · diperbarui ${formatClock(data.updatedAt)})`}
        action={
          <>
            {/* Legend di kanan header hanya untuk layar lebar; di layar kecil
                ia turun ke atas denah supaya judul tidak terjepit. */}
            <div className="hidden lg:block">
              <MapLegend thresholds={data.thresholds} />
            </div>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label="Perbesar denah"
              onClick={() => setExpanded(true)}
            >
              <Expand className="size-4" />
            </Button>
          </>
        }
      >
        <div className="mb-2 lg:hidden">
          <MapLegend thresholds={data.thresholds} />
        </div>
        <DenahMap {...mapProps} />
      </DashboardCard>

      <Dialog open={expanded} onOpenChange={setExpanded}>
        <DialogContent className="max-w-[min(1200px,calc(100vw-2rem))]">
          <DialogHeader>
            <DialogTitle>Denah Parkir — {data.floor}</DialogTitle>
            <DialogDescription>
              Ukuran asli floor plan · diperbarui {formatClock(data.updatedAt)}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <MapLegend thresholds={data.thresholds} />
            <DenahMap {...mapProps} />
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
