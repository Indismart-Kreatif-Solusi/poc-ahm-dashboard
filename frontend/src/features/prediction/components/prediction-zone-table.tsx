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
import { usePredictionZones } from "@/features/prediction/hooks/use-prediction-zones";
import type { PredictionZone } from "@/features/prediction/types";
import type { Period, QueryInput } from "@/lib/api";
import { formatClock, formatNumber } from "@/lib/format";
import { OCCUPANCY_STATUS_STYLE } from "@/lib/occupancy-status";
import { cn } from "@/lib/utils";

// Lebar tidak dipatok per kolom: dengan `table-layout: auto` kolom menyempit
// sendiri mengikuti isi, sehingga tabel muat di kartu seperti Figma.
const COLUMNS = [
  { label: "Zona", className: "" },
  { label: "Kapasitas", className: "text-right" },
  { label: "Saat ini", className: "text-right" },
  { label: "Prediksi puncak", className: "text-right" },
  { label: "Jam puncak", className: "text-right" },
  { label: "Utilisasi prediksi", className: "" },
  { label: "Status", className: "" },
] as const;

function ZoneRow({ item }: { item: PredictionZone }) {
  const style = item.status ? OCCUPANCY_STATUS_STYLE[item.status] : null;
  const percent =
    item.predicted_utilization_pct === null ? null : Math.round(item.predicted_utilization_pct);

  return (
    <TableRow>
      <TableCell className="font-medium text-foreground">{item.zone.name}</TableCell>
      <TableCell className="text-right tabular-nums text-foreground">
        {formatNumber(item.capacity)}
      </TableCell>
      <TableCell className="text-right tabular-nums text-muted-foreground">
        {formatNumber(item.current_count)}
      </TableCell>
      <TableCell className="text-right font-medium tabular-nums text-foreground">
        {item.predicted_peak === null ? "—" : formatNumber(item.predicted_peak)}
      </TableCell>
      <TableCell className="text-right tabular-nums text-muted-foreground">
        {item.peak_at === null ? "—" : formatClock(item.peak_at)}
      </TableCell>
      <TableCell>
        {percent === null ? (
          <span className="text-muted-foreground">—</span>
        ) : (
          <div className="flex items-center gap-2">
            <span className="h-1.5 w-16 shrink-0 overflow-hidden rounded-full bg-muted">
              <span
                className={cn("block h-full rounded-full", style?.bar ?? "bg-muted-foreground/40")}
                style={{ width: `${Math.min(Math.max(percent, 0), 100)}%` }}
              />
            </span>
            <span className="tabular-nums text-foreground">{percent}%</span>
          </div>
        )}
      </TableCell>
      <TableCell>
        {style ? (
          <span className={cn("inline-flex items-center gap-1 text-xs font-medium", style.text)}>
            <Flag className="size-3 shrink-0" aria-hidden />
            {item.status_label || style.label}
          </span>
        ) : (
          <span className="text-xs text-muted-foreground">Belum ada prediksi</span>
        )}
      </TableCell>
    </TableRow>
  );
}

type PredictionZoneTableProps = {
  params: QueryInput;
  period: Period;
  onPeriodChange: (period: Period) => void;
};

/**
 * Tabel "Prediksi per Zona" dari P3 `GET /predictions/zones`.
 *
 * Status memakai ambang yang sama dengan halaman Okupansi, tetapi dihitung
 * dari utilisasi **prediksi** — angkanya datang dari backend lewat
 * `status`/`status_label`, jadi frontend tidak menghitung ulang.
 */
export function PredictionZoneTable({
  params,
  period,
  onPeriodChange,
}: PredictionZoneTableProps) {
  const { data, isError, error } = usePredictionZones({ ...params, period });

  const periodSelect = (
    <PeriodSelect value={period} onChange={onPeriodChange} label="Pilih periode prediksi zona" />
  );

  return (
    <DashboardCard title="Prediksi per Zona" action={periodSelect}>
      {isError && <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>}

      {!data && !isError && (
        <div className="space-y-2">
          {Array.from({ length: 5 }, (_, index) => (
            <Skeleton key={index} className="h-7 w-full" />
          ))}
        </div>
      )}

      {data && data.length === 0 && (
        <p className="text-sm text-muted-foreground">Belum ada prediksi pada filter ini.</p>
      )}

      {data && data.length > 0 && (
        // min-w: di layar sempit tabel digeser ke samping, bukan terhimpit
        <Table className="min-w-[46rem] text-xs">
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
