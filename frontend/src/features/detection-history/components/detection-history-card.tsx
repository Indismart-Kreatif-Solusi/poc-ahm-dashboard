"use client";

import { ArrowDownRight, ArrowUpRight, Download, Image as ImageIcon, Table as TableIcon } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useAreaMap } from "@/features/area-map/hooks/use-area-map";
import { DetectionPagination } from "@/features/detection-history/components/detection-pagination";
import { DetectionToolbar } from "@/features/detection-history/components/detection-toolbar";
import { SnapshotDialog } from "@/features/detection-history/components/snapshot-dialog";
import { DEFAULT_DETECTION_FILTERS } from "@/features/detection-history/constants";
import type { DetectionFilters } from "@/features/detection-history/filter-types";
import { useDetections } from "@/features/detection-history/hooks/use-detections";
import { getDetections } from "@/features/detection-history/services/detection-history-service";
import type { Detection } from "@/features/detection-history/types";
import { downloadCsv, DIRECTION_LABEL, toCsv } from "@/features/detection-history/utils";
import { useZones } from "@/features/zones/hooks/use-zones";
import type { QueryInput } from "@/lib/api";
import { formatDateTimeSeconds } from "@/lib/format";
import { cn } from "@/lib/utils";

// Kolom mengikuti Figma. Lebar kolom diset per kolom supaya tabel tidak "melar"
// saat layar lebar dan tetap nyaman digeser saat layar sempit.
const COLUMNS = [
  { label: "Waktu", className: "w-[15rem]" },
  { label: "ID event", className: "w-[7rem]" },
  { label: "Jenis", className: "w-[11rem]" },
  { label: "Zona", className: "w-[9rem]" },
  { label: "Kamera", className: "w-[13rem]" },
  { label: "Arah", className: "w-[7rem]" },
  { label: "Snapshot", className: "w-[9rem]" },
] as const;

// Warna chip jenis deteksi. Bentuk pill dengan titik warna, mengikuti Figma.
const TYPE_CHIP = {
  safe_zone_violation: {
    className: "bg-status-danger/10 text-status-danger",
    dot: "bg-status-danger",
  },
  people_flow: { className: "bg-brand-ungu/10 text-brand-ungu", dot: "bg-brand-ungu" },
} as const;

// Jenis di luar kontrak saat ini tetap tampil netral, bukan membuat kartu error.
const FALLBACK_CHIP = { className: "bg-muted text-muted-foreground", dot: "bg-muted-foreground" };

// Jeda ketik sebelum pencarian dikirim; mencegah satu request per huruf.
const SEARCH_DEBOUNCE_MS = 300;

/** Filter UI -> parameter query kontrak D1 (nama snake_case diurus `buildQueryParams`). */
function toQueryInput(filters: DetectionFilters): QueryInput {
  return {
    q: filters.q || undefined,
    type: filters.type || undefined,
    zoneId: filters.zoneId ?? undefined,
    cameraId: filters.cameraId ?? undefined,
    direction: filters.direction || undefined,
    startDate: filters.startDate || undefined,
    endDate: filters.endDate || undefined,
    page: filters.page,
    perPage: filters.perPage,
  };
}

/**
 * Kolom Snapshot: tombol "Buka snapshot" yang membuka dialog berisi foto
 * lengkap + kotak deteksi, sama seperti Live View. Sebelumnya tautan ini
 * membuka file gambar mentah di tab baru sehingga konteks event hilang.
 */
function SnapshotCell({ item, onOpen }: { item: Detection; onOpen: (id: number) => void }) {
  if (!item.snapshot_url) {
    return <span className="text-muted-foreground">-</span>;
  }

  return (
    <button
      type="button"
      onClick={() => onOpen(item.id)}
      aria-label={`Buka snapshot ${item.event_code}`}
      className="inline-flex items-center gap-1 whitespace-nowrap text-brand-ungu hover:underline focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
    >
      <ImageIcon className="size-3" aria-hidden />
      Buka snapshot
    </button>
  );
}

/** Arah arus orang dengan panah: ↘ masuk, ↗ keluar (sesuai Figma). */
function DirectionCell({ direction }: { direction: Detection["direction"] }) {
  if (!direction) {
    return <span className="text-muted-foreground">-</span>;
  }

  const Icon = direction === "IN" ? ArrowDownRight : ArrowUpRight;

  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap text-muted-foreground">
      <Icon className="size-3.5 shrink-0" aria-hidden />
      {DIRECTION_LABEL[direction]}
    </span>
  );
}

function DetectionRow({
  item,
  onOpenSnapshot,
}: {
  item: Detection;
  onOpenSnapshot: (id: number) => void;
}) {
  const chip = TYPE_CHIP[item.type as keyof typeof TYPE_CHIP] ?? FALLBACK_CHIP;

  return (
    <TableRow>
      <TableCell className="text-foreground tabular-nums">
        {formatDateTimeSeconds(item.detected_at)}
      </TableCell>
      <TableCell className="font-medium whitespace-nowrap text-foreground tabular-nums">
        {item.event_code}
      </TableCell>
      <TableCell>
        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium whitespace-nowrap",
            chip.className,
          )}
        >
          <span aria-hidden className={cn("size-1.5 rounded-full", chip.dot)} />
          {item.type_label}
        </span>
      </TableCell>
      <TableCell className="whitespace-nowrap text-foreground">{item.zone.name}</TableCell>
      {/* Nama kamera lengkap seperti Figma ("CAM-01 Ramp Masuk"), bukan hanya kodenya */}
      <TableCell className="text-muted-foreground">{item.camera.name || item.camera.code}</TableCell>
      <TableCell>
        <DirectionCell direction={item.direction} />
      </TableCell>
      <TableCell>
        <SnapshotCell item={item} onOpen={onOpenSnapshot} />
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
  const [filters, setFilters] = useState<DetectionFilters>(DEFAULT_DETECTION_FILTERS);
  const [search, setSearch] = useState("");
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  // ID deteksi yang dialognya terbuka; `null` = tertutup.
  const [snapshotId, setSnapshotId] = useState<number | null>(null);

  // Setiap perubahan filter kembali ke halaman 1, kecuali perubahan halaman itu sendiri.
  const updateFilters = (patch: Partial<DetectionFilters>) => {
    setFilters((current) => ({ ...current, ...patch, page: patch.page ?? 1 }));
  };

  useEffect(() => {
    const timer = setTimeout(() => {
      setFilters((current) =>
        current.q === search.trim() ? current : { ...current, q: search.trim(), page: 1 },
      );
    }, SEARCH_DEBOUNCE_MS);

    return () => clearTimeout(timer);
  }, [search]);

  const query = useMemo(() => toQueryInput(filters), [filters]);
  const { data, meta, isError, error } = useDetections(query);

  // Pilihan dropdown zona & kamera memakai sumber yang sama dengan kartu Peta,
  // supaya nilainya pasti cocok dengan `zone.id` / `camera.id` di data deteksi.
  const zones = useZones();
  const map = useAreaMap();

  const totalPages = meta?.total_pages ?? 1;

  async function handleExport() {
    setExportError(null);
    setExporting(true);

    try {
      // Ekspor mengikuti filter aktif, bukan hanya 10 baris yang terlihat.
      const total = meta?.total ?? 0;
      const result = await getDetections({
        ...query,
        page: 1,
        perPage: Math.max(total, 1),
      });

      downloadCsv(`history-deteksi-${new Date().toISOString().slice(0, 10)}.csv`, toCsv(result.data));
    } catch (cause) {
      setExportError(cause instanceof Error ? cause.message : "Ekspor gagal.");
    } finally {
      setExporting(false);
    }
  }

  const exportButton = (
    <Button
      variant="outline"
      size="sm"
      onClick={handleExport}
      disabled={exporting || !meta || meta.total === 0}
      className="gap-1.5 text-xs"
    >
      <Download className="size-3.5" />
      {exporting ? "Mengekspor…" : "Ekspor CSV"}
    </Button>
  );

  return (
    <>
      <DashboardCard
        title="History Deteksi"
        icon={TableIcon}
        description="(arus orang & pelanggaran safe zone)"
        action={exportButton}
        className="h-full"
      >
        <DetectionToolbar
          filters={filters}
          zones={zones.data}
          cameras={map.data?.cameras}
          onChange={updateFilters}
          onReset={() => {
            setSearch("");
            setFilters(DEFAULT_DETECTION_FILTERS);
          }}
        />

        {exportError && <p className="mt-2 text-xs text-status-danger">{exportError}</p>}

        <div className="mt-3">
          {isError && (
            <p className="text-sm text-status-danger">Gagal memuat data: {error?.message}</p>
          )}
          {!data && !isError && <DetectionTableSkeleton />}
          {data && data.length === 0 && (
            <p className="text-sm text-muted-foreground">Belum ada deteksi pada filter ini.</p>
          )}
          {data && data.length > 0 && (
            // min-w: di layar sempit tabel bisa digeser ke samping, bukan terhimpit
            <Table className="min-w-[56rem] text-xs">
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
                  <DetectionRow
                    key={item.id}
                    item={item}
                    onOpenSnapshot={setSnapshotId}
                  />
                ))}
              </TableBody>
            </Table>
          )}

          {meta && (
            <DetectionPagination
              page={meta.page}
              perPage={meta.per_page}
              total={meta.total}
              totalPages={totalPages}
              onPageChange={(page) => updateFilters({ page })}
              onPerPageChange={(perPage) => updateFilters({ perPage })}
            />
          )}
        </div>
      </DashboardCard>

      <SnapshotDialog detectionId={snapshotId} onClose={() => setSnapshotId(null)} />
    </>
  );
}
