"use client";

import { LayoutGrid, ListFilter, MapPin } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useAreaMap } from "@/features/area-map/hooks/use-area-map";
import { useAreaFilter } from "@/features/dashboard/components/area-filter-provider";
import { ALL_AREAS_LABEL } from "@/features/dashboard/constants";
import { cn } from "@/lib/utils";

export function AreaFilterBar() {
  const { areaId, setAreaId } = useAreaFilter();
  const { data } = useAreaMap();

  // Pilihan diambil dari data zona, jadi nama zona tidak ditulis dua kali
  const options = [
    { id: null, label: ALL_AREAS_LABEL },
    ...(data?.zones ?? []).map((zone) => ({ id: zone.id, label: zone.name })),
  ];

  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="flex min-w-0 items-center gap-3">
        <span className="flex shrink-0 items-center gap-1.5 text-sm text-muted-foreground">
          <MapPin className="size-4" />
          Filter area
        </span>

        <div
          role="radiogroup"
          aria-label="Filter area"
          className="flex max-w-full overflow-x-auto rounded-lg bg-muted p-1"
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

      {/* Visual saja, belum ada fungsi */}
      <div className="flex items-center gap-1">
        <Button variant="ghost" size="sm">
          <LayoutGrid />
          Widgets
        </Button>
        <Button variant="ghost" size="sm">
          <ListFilter />
          Filter
        </Button>
      </div>
    </div>
  );
}
