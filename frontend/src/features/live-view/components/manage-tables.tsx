"use client";

import { Cctv, Map as MapIcon, Pencil, Plus, Trash2 } from "lucide-react";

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
import type { Camera, CamerasMeta, CameraStatus } from "@/features/cctv/types";
import { CardError } from "@/components/shared/card-error";
import type { Zone, ZonesMeta } from "@/features/zones/types";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

const HEAD_CLASS =
  "h-8 bg-muted/70 text-[11px] font-medium text-muted-foreground first:rounded-l-md last:rounded-r-md";

export function CameraStatusBadge({ status }: { status: CameraStatus }) {
  const online = status === "online";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium whitespace-nowrap",
        online ? "bg-status-safe/10 text-status-safe" : "bg-status-danger/10 text-status-danger",
      )}
    >
      <span
        aria-hidden
        className={cn("size-1.5 rounded-full", online ? "bg-status-safe" : "bg-status-danger")}
      />
      {online ? "Online" : "Offline"}
    </span>
  );
}

function EditButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <Button size="xs" variant="outline" aria-label={label} onClick={onClick}>
      <Pencil /> Edit
    </Button>
  );
}

function DeleteButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <Button size="xs" variant="outline" aria-label={label} onClick={onClick}>
      <Trash2 /> Hapus
    </Button>
  );
}

function SkeletonRows({ cols }: { cols: number }) {
  return Array.from({ length: 4 }, (_, row) => (
    <TableRow key={row} className="hover:bg-transparent">
      {Array.from({ length: cols }, (_, col) => (
        <TableCell key={col}>
          <Skeleton className="h-4 w-full" />
        </TableCell>
      ))}
    </TableRow>
  ));
}

function EmptyRow({ cols, text }: { cols: number; text: string }) {
  return (
    <TableRow className="hover:bg-transparent">
      <TableCell colSpan={cols} className="py-8 text-center text-muted-foreground">
        {text}
      </TableCell>
    </TableRow>
  );
}

type TableCardProps<T, M> = {
  data: T[] | undefined;
  meta: M | undefined;
  error: Error | null;
  onRetry: () => void;
  onAdd: () => void;
  onEdit: (item: T) => void;
  onDelete: (item: T) => void;
};

/** Card "Kamera" — tabel kelola kamera. C1 `GET /cameras`. */
export function CameraTableCard({
  data,
  meta,
  error,
  onRetry,
  onAdd,
  onEdit,
  onDelete,
}: TableCardProps<Camera, CamerasMeta>) {
  return (
    <DashboardCard
      title="Kamera"
      icon={Cctv}
      description={meta ? `(${meta.total} kamera · ${meta.online} online)` : undefined}
      action={
        <Button size="sm" onClick={onAdd}>
          <Plus /> Tambah kamera
        </Button>
      }
    >
      {error && !data ? (
        <CardError error={error} onRetry={onRetry} />
      ) : (
        <div className="max-h-[300px] overflow-y-auto">
          <Table className="text-xs">
            <TableHeader className="sticky top-0 z-10 bg-card [&_tr]:border-0">
              <TableRow className="hover:bg-transparent">
                <TableHead className={cn(HEAD_CLASS, "w-10")}>ID</TableHead>
                <TableHead className={HEAD_CLASS}>Nama kamera</TableHead>
                <TableHead className={HEAD_CLASS}>Stream URL</TableHead>
                <TableHead className={cn(HEAD_CLASS, "w-24")}>Status</TableHead>
                <TableHead className={cn(HEAD_CLASS, "w-20")}>Aksi</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {!data ? (
                <SkeletonRows cols={5} />
              ) : data.length === 0 ? (
                <EmptyRow cols={5} text="Belum ada kamera." />
              ) : (
                data.map((camera) => (
                  <TableRow key={camera.id}>
                    <TableCell className="text-muted-foreground tabular-nums">
                      {camera.id}
                    </TableCell>
                    <TableCell className="font-medium text-foreground">{camera.name}</TableCell>
                    <TableCell
                      className="max-w-56 truncate font-mono text-muted-foreground"
                      title={camera.stream_url}
                    >
                      {camera.stream_url}
                    </TableCell>
                    <TableCell>
                      <CameraStatusBadge status={camera.status} />
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-1">
                        <EditButton label={`Edit ${camera.name}`} onClick={() => onEdit(camera)} />
                        <DeleteButton
                          label={`Hapus ${camera.name}`}
                          onClick={() => onDelete(camera)}
                        />
                      </div>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      )}
    </DashboardCard>
  );
}

/** Card "Zona" — tabel kelola zona. Z1 `GET /zones`. */
export function ZoneTableCard({
  data,
  meta,
  error,
  onRetry,
  onAdd,
  onEdit,
  onDelete,
}: TableCardProps<Zone, ZonesMeta>) {
  return (
    <DashboardCard
      title="Zona"
      icon={MapIcon}
      description={
        meta
          ? `(${meta.total} zona · total kapasitas ${formatNumber(meta.total_capacity)})`
          : undefined
      }
      action={
        <Button size="sm" onClick={onAdd}>
          <Plus /> Tambah zona
        </Button>
      }
    >
      {error && !data ? (
        <CardError error={error} onRetry={onRetry} />
      ) : (
        <div className="max-h-[300px] overflow-y-auto">
          <Table className="text-xs">
            <TableHeader className="sticky top-0 z-10 bg-card [&_tr]:border-0">
              <TableRow className="hover:bg-transparent">
                <TableHead className={cn(HEAD_CLASS, "w-10")}>ID</TableHead>
                <TableHead className={HEAD_CLASS}>Nama zona</TableHead>
                <TableHead className={HEAD_CLASS}>Tipe zona</TableHead>
                <TableHead className={cn(HEAD_CLASS, "w-24 text-right")}>Kapasitas</TableHead>
                <TableHead className={cn(HEAD_CLASS, "w-20")}>Aksi</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {!data ? (
                <SkeletonRows cols={5} />
              ) : data.length === 0 ? (
                <EmptyRow cols={5} text="Belum ada zona." />
              ) : (
                data.map((zone) => (
                  <TableRow key={zone.id}>
                    <TableCell className="text-muted-foreground tabular-nums">{zone.id}</TableCell>
                    <TableCell className="font-medium text-foreground">{zone.name}</TableCell>
                    <TableCell className="text-muted-foreground">{zone.type_label}</TableCell>
                    <TableCell className="text-right tabular-nums">
                      {formatNumber(zone.capacity)}
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-1">
                        <EditButton label={`Edit ${zone.name}`} onClick={() => onEdit(zone)} />
                        <DeleteButton
                          label={`Hapus ${zone.name}`}
                          onClick={() => onDelete(zone)}
                        />
                      </div>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      )}
    </DashboardCard>
  );
}
