"use client";

import { Flag, Table as TableIcon } from "lucide-react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { useCardExpand } from "@/components/shared/expandable-card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useDetectionHistory } from "@/features/detection-history/hooks/use-detection-history";
import type { Detection, DetectionStatus } from "@/features/detection-history/types";
import { cn } from "@/lib/utils";

// Warna status tetap (bukan palet brand), sesuai Color Guide
const STATUS_CONFIG: Record<DetectionStatus, { label: string; className: string }> = {
  open: { label: "Terbuka", className: "text-status-danger" },
  processing: { label: "Diproses", className: "text-status-warning" },
  done: { label: "Selesai", className: "text-status-safe" },
};

const COLUMNS = ["Waktu", "Area", "Jenis deteksi", "Okupansi", "Kamera", "Status"];

function StatusFlag({ status }: { status: DetectionStatus }) {
  const config = STATUS_CONFIG[status];

  return (
    <span className={cn("inline-flex items-center gap-1 font-medium", config.className)}>
      <Flag className="size-3" />
      {config.label}
    </span>
  );
}

function DetectionRow({ item }: { item: Detection }) {
  return (
    <TableRow>
      <TableCell className="text-muted-foreground tabular-nums">{item.time}</TableCell>
      <TableCell className="font-medium text-foreground">{item.area}</TableCell>
      <TableCell className="text-foreground">{item.type}</TableCell>
      <TableCell className="text-foreground tabular-nums">{item.detail}</TableCell>
      <TableCell className="text-muted-foreground">{item.camera}</TableCell>
      <TableCell>
        <StatusFlag status={item.status} />
      </TableCell>
    </TableRow>
  );
}

function DetectionTableSkeleton() {
  return (
    <div className="space-y-2">
      {Array.from({ length: 7 }, (_, index) => (
        <Skeleton key={index} className="h-7 w-full" />
      ))}
    </div>
  );
}

export function DetectionHistoryCard() {
  const { data, isError, error } = useDetectionHistory();
  const { expanded } = useCardExpand();
  const meta = data ? `(${data.totalToday} pelanggaran hari ini)` : undefined;

  return (
    <DashboardCard title="History Deteksi" icon={TableIcon} meta={meta} className="h-full">
      {isError && <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>}
      {!data && !isError && <DetectionTableSkeleton />}
      {data && (
        <Table className={cn("text-xs", expanded && "text-sm [&_td]:py-3.5")}>
          <TableHeader>
            <TableRow className="border-0 bg-muted/60 hover:bg-muted/60">
              {COLUMNS.map((column) => (
                <TableHead
                  key={column}
                  className="h-8 text-xs font-medium whitespace-nowrap text-muted-foreground"
                >
                  {column}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.items.map((item) => (
              <DetectionRow key={item.id} item={item} />
            ))}
          </TableBody>
        </Table>
      )}
    </DashboardCard>
  );
}