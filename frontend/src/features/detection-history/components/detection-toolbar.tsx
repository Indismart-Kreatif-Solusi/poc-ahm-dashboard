"use client";

import { CalendarDays, RotateCcw, Search, X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { AreaCamera } from "@/features/area-map/types";
import { DIRECTION_OPTIONS, TYPE_OPTIONS } from "@/features/detection-history/constants";
import type { DetectionFilters } from "@/features/detection-history/filter-types";
import type { Zone } from "@/features/zones/types";
import { formatDateOnly } from "@/lib/format";
import { cn } from "@/lib/utils";

const ALL = "all";

type DetectionToolbarProps = {
  filters: DetectionFilters;
  zones?: Zone[];
  cameras?: AreaCamera[];
  onChange: (patch: Partial<DetectionFilters>) => void;
  onReset: () => void;
};

const selectTriggerClass = "text-xs data-[size=sm]:h-8";

/** Label tombol rentang tanggal, mis. "16 Nov 2026 – 17 Nov 2026". */
function rangeLabel(start: string, end: string) {
  if (!start && !end) return "Semua tanggal";
  if (start && !end) return `≥ ${formatDateOnly(start)}`;
  if (!start && end) return `≤ ${formatDateOnly(end)}`;
  return `${formatDateOnly(start)} – ${formatDateOnly(end)}`;
}

export function DetectionToolbar({
  filters,
  zones = [],
  cameras = [],
  onChange,
  onReset,
}: DetectionToolbarProps) {
  const [rangeOpen, setRangeOpen] = useState(false);
  const hasRange = Boolean(filters.startDate || filters.endDate);

  return (
    <div className="flex flex-wrap items-center gap-2">
      {/* Pencarian: ID event atau kamera */}
      <label className="relative flex min-w-0 flex-1 items-center sm:max-w-72">
        <Search className="pointer-events-none absolute left-2.5 size-3.5 text-muted-foreground" />
        <span className="sr-only">Cari ID event atau kamera</span>
        <input
          type="search"
          value={filters.q}
          onChange={(event) => onChange({ q: event.target.value })}
          placeholder="Cari ID event atau kamera…"
          className="h-8 w-full rounded-md border border-input bg-transparent pr-2.5 pl-8 text-xs shadow-xs outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
        />
      </label>

      {/* Rentang tanggal. Memakai input tanggal bawaan browser supaya tidak
          menambah dependensi date picker. */}
      <div className="relative">
        <Button
          variant="outline"
          size="sm"
          aria-expanded={rangeOpen}
          onClick={() => setRangeOpen((open) => !open)}
          className={cn(
            "gap-1.5 text-xs font-normal",
            hasRange ? "text-foreground" : "text-muted-foreground",
          )}
        >
          <CalendarDays className="size-3.5" />
          {rangeLabel(filters.startDate, filters.endDate)}
          {hasRange && (
            <span
              role="button"
              tabIndex={0}
              aria-label="Hapus rentang tanggal"
              onClick={(event) => {
                event.stopPropagation();
                onChange({ startDate: "", endDate: "" });
              }}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.stopPropagation();
                  onChange({ startDate: "", endDate: "" });
                }
              }}
              className="ml-1 rounded-sm p-0.5 hover:bg-muted"
            >
              <X className="size-3" />
            </span>
          )}
        </Button>

        {rangeOpen && (
          <>
            {/* Klik di luar panel menutup popover */}
            <button
              type="button"
              aria-hidden
              tabIndex={-1}
              onClick={() => setRangeOpen(false)}
              className="fixed inset-0 z-40 cursor-default"
            />
            <div className="absolute top-full left-0 z-50 mt-1 w-64 rounded-md border bg-popover p-3 text-xs shadow-md">
              <p className="mb-2 font-medium text-foreground">Rentang tanggal</p>
              <div className="space-y-2">
                <label className="block">
                  <span className="mb-1 block text-muted-foreground">Dari</span>
                  <input
                    type="date"
                    value={filters.startDate}
                    max={filters.endDate || undefined}
                    onChange={(event) => onChange({ startDate: event.target.value })}
                    className="h-8 w-full rounded-md border border-input bg-transparent px-2 text-xs outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
                  />
                </label>
                <label className="block">
                  <span className="mb-1 block text-muted-foreground">Sampai</span>
                  <input
                    type="date"
                    value={filters.endDate}
                    min={filters.startDate || undefined}
                    onChange={(event) => onChange({ endDate: event.target.value })}
                    className="h-8 w-full rounded-md border border-input bg-transparent px-2 text-xs outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
                  />
                </label>
              </div>
              <Button
                variant="secondary"
                size="sm"
                className="mt-3 w-full text-xs"
                onClick={() => setRangeOpen(false)}
              >
                Selesai
              </Button>
            </div>
          </>
        )}
      </div>

      {/* Jenis deteksi */}
      <Select
        value={filters.type === "" ? ALL : filters.type}
        onValueChange={(value) =>
          onChange({ type: value === ALL ? "" : (value as DetectionFilters["type"]) })
        }
      >
        <SelectTrigger size="sm" aria-label="Filter jenis deteksi" className={selectTriggerClass}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper" align="start">
          <SelectItem value={ALL}>Jenis: Semua</SelectItem>
          {TYPE_OPTIONS.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      {/* Zona */}
      <Select
        value={filters.zoneId === null ? ALL : String(filters.zoneId)}
        onValueChange={(value) =>
          onChange({ zoneId: value === ALL ? null : Number(value) })
        }
      >
        <SelectTrigger size="sm" aria-label="Filter zona" className={selectTriggerClass}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper" align="start">
          <SelectItem value={ALL}>Zona: Semua</SelectItem>
          {zones.map((zone) => (
            <SelectItem key={zone.id} value={String(zone.id)}>
              {zone.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      {/* Kamera */}
      <Select
        value={filters.cameraId === null ? ALL : String(filters.cameraId)}
        onValueChange={(value) =>
          onChange({ cameraId: value === ALL ? null : Number(value) })
        }
      >
        <SelectTrigger size="sm" aria-label="Filter kamera" className={selectTriggerClass}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper" align="start">
          <SelectItem value={ALL}>Kamera: Semua</SelectItem>
          {cameras.map((camera) => (
            <SelectItem key={camera.id} value={String(camera.id)}>
              {camera.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      {/* Arah */}
      <Select
        value={filters.direction === "" ? ALL : filters.direction}
        onValueChange={(value) =>
          onChange({ direction: value === ALL ? "" : (value as DetectionFilters["direction"]) })
        }
      >
        <SelectTrigger size="sm" aria-label="Filter arah" className={selectTriggerClass}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper" align="start">
          <SelectItem value={ALL}>Arah: Semua</SelectItem>
          {DIRECTION_OPTIONS.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      {/* Reset filter mengikuti Figma: menempel setelah dropdown Arah, teks & ikon ungu */}
      <Button
        variant="ghost"
        size="sm"
        onClick={onReset}
        className="gap-1.5 px-1.5 text-xs font-normal text-brand-ungu hover:bg-transparent hover:text-brand-ungu/80"
      >
        <RotateCcw className="size-3.5" />
        Reset filter
      </Button>
    </div>
  );
}
