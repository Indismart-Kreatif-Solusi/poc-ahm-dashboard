"use client";

import { MapPin } from "lucide-react";

import { useAreaFilter } from "@/features/dashboard/components/area-filter-provider";
import { ALL_AREAS_LABEL } from "@/features/dashboard/constants";
import { useZones } from "@/features/zones/hooks/use-zones";
import { cn } from "@/lib/utils";

export function AreaFilterBar() {
  const { areaId, setAreaId } = useAreaFilter();
  // Daftar zona cukup dari Z1 (tanpa polling) — polling denah hanya milik kartu peta.
  const { data } = useZones();

  // Pilihan diambil dari data zona, jadi nama zona tidak ditulis dua kali.
  // Urutannya mengikuti data (id naik), bukan urutan manual di Figma.
  const options = [
    { id: null, label: ALL_AREAS_LABEL },
    ...(data ?? []).map((zone) => ({ id: zone.id, label: zone.name })),
  ];

  return (
    <div className="flex min-w-0 flex-col gap-2 sm:flex-row sm:items-center sm:gap-3">
      <span className="flex shrink-0 items-center gap-1.5 text-sm text-muted-foreground">
        <MapPin className="size-4" />
        Filter area
      </span>

      {/* Menyusut mengikuti isi (bukan memenuhi baris seperti sebelumnya), dan
          bisa digeser ke samping kalau chip tidak muat di layar sempit */}
      <div
        role="radiogroup"
        aria-label="Filter area"
        className="flex min-w-0 overflow-x-auto rounded-lg bg-muted p-1"
      >
        {options.map((option) => {
          const active = option.id === areaId;

          return (
            <button
              key={option.id ?? "all"}
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => setAreaId(option.id)}
              className={cn(
                "rounded-md px-3 py-1.5 text-sm font-medium whitespace-nowrap transition-colors",
                active
                  ? "bg-card text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {option.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
