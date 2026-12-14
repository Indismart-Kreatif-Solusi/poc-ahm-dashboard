"use client";

import { Flag } from "lucide-react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { PeriodSelect } from "@/features/dashboard/components/period-select";
import { OCCUPANCY_STATUS_STYLE } from "@/features/occupancy/constants";
import { useOccupancyZones } from "@/features/occupancy/hooks/use-occupancy-zones";
import type { OccupancyZone } from "@/features/occupancy/types";
import type { Period, QueryInput } from "@/lib/api";
import { formatClock, formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

// Kolom mengikuti Figma. Lebar tidak dipatok per kolom: dengan `table-layout: auto`
// kolom menyempit sendiri mengikuti isi, sehingga tabel muat di kartu (Figma)
// dan baru bisa digeser ke samping saat layar benar-benar sempit.
const COLUMNS = [
  { label: "Zona", className: "" },
  { label: "Tipe zona", className: "" },
  { label: "Kapasitas", className: "text-right" },
  { label: "Saat ini", className: "text-right" },
  { label: "Utilisasi", className: "" },
  { label: "Puncak periode", className: "" },
  { label: "Status", className: "" },
] as const;

type OccupancyZoneTableProps = {
  params: QueryInput;
  period: Period;
  onPeriodChange: (period: Period) => void;
};

function ZoneRow({ item }: { item: OccupancyZone }) {
  const style = OCCUPANCY_STATUS_STYLE[item.status];
  const percent = Math.round(item.utilization_pct);

  return (
    <TableRow>
      <TableCell className="font-medium text-foreground">{item.zone.name}</TableCell>
      <TableCell className="text-muted-foreground">
        {item.zone.type_label ?? item.zone.type}
      </TableCell>
      <TableCell className="text-right tabular-nums text-foreground">
        {formatNumber(item.capacity)}
      </TableCell>
      <TableCell className="text-right font-medium tabular-nums text-foreground">
        {formatNumber(item.current_count)}
      </TableCell>
      <TableCell>
        {/* Batang + angka: warna batang menunjukkan status, angkanya tetap terbaca */}
        <div className="flex items-center gap-2">
          <span className="h-1.5 w-16 shrink-0 overflow-hidden rounded-full bg-muted">
            <span
              className={cn("block h-full rounded-full", style.bar)}
              style={{ width: `${Math.min(Math.max(percent, 0), 100)}%` }}
            />
          </span>
          <span className="tabular-nums text-foreground">{percent}%</span>
        </div>
      </TableCell>
      <TableCell className="tabular-nums text-muted-foreground">
        {item.peak
          ? `${formatClock(item.peak.at)} · ${formatNumber(item.peak.count)}`
          : "Belum ada data"}
      </TableCell>
      <TableCell>
        <span className={cn("inline-flex items-center gap-1 text-xs font-medium", style.text)}>
          <Flag className="size-3 shrink-0" aria-hidden />
          {item.status_label || style.label}
        </span>
      </TableCell>
    </TableRow>
  );
}

/**
 * Tabel "Okupansi per Zona" dari O2 `GET /occupancy/zones`.
 *
 * Status mengikuti acceptance criteria tiket #38 (aman < 85%, waspada 85-89%,
 * kritis >= 90%) — angkanya datang dari backend lewat `status`/`status_label`,
 * jadi frontend tidak menghitung ulang ambangnya.
 */
export function OccupancyZoneTable({ params, period, onPeriodChange }: OccupancyZoneTableProps) {
  const { data, isError, error } = useOccupancyZones({ ...params, period });

  const periodSelect = (
    <PeriodSelect value={period} onChange={onPeriodChange} label="Pilih periode okupansi zona" />
  );

  return (
    <DashboardCard title="Okupansi per Zona" action={periodSelect} className="h-full" fillHeight>
      {isError && (
        <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>
      )}

      {!data && !isError && (
        <div className="space-y-2">
          {Array.from({ length: 5 }, (_, index) => (
            <Skeleton key={index} className="h-7 w-full" />
          ))}
        </div>
      )}

      {data && data.length === 0 && (
        <p className="text-sm text-muted-foreground">Belum ada data zona pada filter ini.</p>
      )}

      {data && data.length > 0 && (
        // min-w: di layar sempit tabel digeser ke samping, bukan terhimpit
        <Table className="min-w-[43rem] text-xs">
          <TableHeader>
            <TableRow className="border-0 bg-muted/60 hover:bg-muted/60">
              {COLUMNS.map((column) => (
                <TableHead
                  key={column.label}
                  className={cn(
                    "h-8 text-xs font-medium whitespace-nowrap text-muted-foreground",
                    column.className,
                  )}
                >
                  {column.label}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.map((item) => (
              <ZoneRow key={item.zone.id} item={item} />
            ))}
          </TableBody>
        </Table>
      )}
    </DashboardCard>
  );
}
