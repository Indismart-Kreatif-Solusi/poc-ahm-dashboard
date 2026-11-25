"use client";

import { DashboardCard } from "@/components/shared/dashboard-card";
import type { RiskThresholds } from "@/features/area-map/types";
import { getRiskLevel, RISK_COLOR } from "@/features/area-map/utils";
import type { OccupancyZone } from "@/features/occupancy/types";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

type ZoneListCardProps = {
  zones: OccupancyZone[];
  thresholds: RiskThresholds;
  activeId: number | null;
  onHover: (id: number | null) => void;
  onSelect: (id: number) => void;
};

/**
 * Kartu "Zona (isi saat ini)" — daftar zona dengan isi/kapasitas dan progress bar.
 *
 * Urutan mengikuti Figma: utilisasi tertinggi di atas. Kamera offline ditandai
 * "(offline)" pada baris keterangan, sama seperti desain.
 *
 * Tata letak memakai grid dua kolom: titik status di kolom kiri, teks di kanan,
 * dan progress bar membentang penuh selebar kartu (sesuai Figma, bar mulai dari
 * kolom titik, bukan dari awal teks).
 */
export function ZoneListCard({ zones, thresholds, activeId, onHover, onSelect }: ZoneListCardProps) {
  const sorted = [...zones].sort((a, b) => b.utilization_pct - a.utilization_pct);

  return (
    <DashboardCard title="Zona" description="(isi saat ini)">
      <ul className="flex flex-col gap-2.5">
        {sorted.map((zone) => {
          const level = getRiskLevel(zone.utilization_pct, thresholds);
          const color = RISK_COLOR[level];
          const cameras = zone.cameras
            .map((camera) => (camera.status === "offline" ? `${camera.code} (offline)` : camera.code))
            .join(", ");

          return (
            <li key={zone.zone.id}>
              <button
                type="button"
                onMouseEnter={() => onHover(zone.zone.id)}
                onMouseLeave={() => onHover(null)}
                onFocus={() => onHover(zone.zone.id)}
                onBlur={() => onHover(null)}
                onClick={() => onSelect(zone.zone.id)}
                aria-label={`${zone.zone.name}: ${zone.current_count} dari ${zone.capacity} orang`}
                className={cn(
                  "grid w-full grid-cols-[auto_minmax(0,1fr)] items-start gap-x-2 rounded-lg py-1 text-left transition-colors focus-visible:ring-3 focus-visible:ring-brand-ungu/40 focus-visible:outline-none",
                  activeId === zone.zone.id ? "bg-muted" : "hover:bg-muted/60",
                )}
              >
                <span
                  aria-hidden
                  className="mt-1.5 size-2.5 shrink-0 rounded-[3px]"
                  style={{ background: color }}
                />
                <div className="min-w-0">
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="truncate text-sm font-semibold text-brand-navy">
                      {zone.zone.name}
                    </p>
                    <span className="shrink-0 text-sm font-semibold tabular-nums text-brand-navy">
                      {formatNumber(zone.current_count)} / {formatNumber(zone.capacity)}
                    </span>
                  </div>
                  <p className="truncate text-xs text-muted-foreground">
                    {zone.zone.type_label}
                    {cameras && ` · ${cameras}`}
                  </p>
                </div>
                <div className="col-span-2 mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-muted">
                  <div
                    className="h-full rounded-full transition-[width]"
                    style={{
                      width: `${Math.min(zone.utilization_pct, 100)}%`,
                      background: color,
                    }}
                  />
                </div>
              </button>
            </li>
          );
        })}
      </ul>
    </DashboardCard>
  );
}
