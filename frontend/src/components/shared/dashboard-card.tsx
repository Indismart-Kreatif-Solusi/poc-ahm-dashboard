"use client";

import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { LucideIcon } from "lucide-react";

import { cn } from "@/lib/utils";

type DashboardCardProps = {
  title: string;
  /** Kosong = judul tanpa ikon (mis. kartu "Informasi Pengguna" di halaman Pengaturan). */
  icon?: LucideIcon;
  /** Keterangan kecil tepat setelah judul, mis. "(arus orang & pelanggaran safe zone)". */
  description?: string;
  /** Keterangan kecil di kanan, menempel pada kontrol (mis. granularitas, lantai). */
  meta?: string;
  action?: React.ReactNode; // kontrol tambahan di kanan atas, misalnya dropdown area
  fillHeight?: boolean; // isi kartu mengisi sisa tinggi kartu (untuk kartu yang tingginya ikut kartu sebelah)
  /** Jarak tepi kartu: `sm` 16px (default dashboard), `md` 24px (mis. halaman Pengaturan). */
  padding?: "sm" | "md";
  contentClassName?: string;
  className?: string;
  children: React.ReactNode;
};

export function DashboardCard({
  title,
  icon: Icon,
  description,
  meta,
  action,
  fillHeight = false,
  padding = "sm",
  contentClassName,
  className,
  children,
}: DashboardCardProps) {
  return (
    <Card
      size="sm"
      // CSS variable, bukan kelas: `data-[size=sm]` di Card punya specificity lebih
      // tinggi daripada kelas biasa, jadi override lewat style lebih pasti.
      style={padding === "md" ? ({ "--card-spacing": "24px" } as React.CSSProperties) : undefined}
      className={cn("gap-3", className)}
    >
      <CardHeader>
        {/* Judul + keterangan dalam satu sel grid, supaya keterangan menempel
            pada judul (Figma) dan tidak ikut terdorong ke kanan. */}
        <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5">
          <CardTitle className="flex items-center gap-2 text-sm font-medium">
            {Icon && <Icon className="size-4 shrink-0 text-muted-foreground" />}
            {title}
          </CardTitle>
          {description && <p className="min-w-0 text-xs text-muted-foreground">{description}</p>}
          {/* Layar kecil: keterangan kanan pindah ke sini supaya judul tidak terjepit */}
          {meta && <p className="text-xs text-muted-foreground sm:hidden">{meta}</p>}
        </div>

        {/* Urutan mengikuti Figma: keterangan, lalu kontrol kartu (dropdown).
            flex-wrap: di kartu sempit, kontrol turun ke baris baru, bukan berdesakan. */}
        <CardAction className="flex flex-wrap items-center justify-end gap-2">
          {meta && <span className="hidden text-xs text-muted-foreground sm:inline">{meta}</span>}
          {action}
        </CardAction>
      </CardHeader>
      <CardContent className={cn(fillHeight && "flex min-h-0 flex-1 flex-col", contentClassName)}>
        {children}
      </CardContent>
    </Card>
  );
}
