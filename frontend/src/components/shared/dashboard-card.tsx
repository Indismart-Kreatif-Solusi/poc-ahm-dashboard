
"use client";

import { Maximize2, Minimize2, type LucideIcon } from "lucide-react";

import { useCardExpand } from "@/components/shared/expandable-card";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

type DashboardCardProps = {
  title: string;
  icon: LucideIcon;
  meta?: string;
  action?: React.ReactNode; // kontrol tambahan di kanan atas, misalnya dropdown area
  centerContent?: boolean; // saat diperbesar, isi dipusatkan (untuk kartu KPI)
  fillHeight?: boolean; // isi kartu mengisi sisa tinggi kartu (untuk kartu yang tingginya ikut kartu sebelah)
  className?: string;
  children: React.ReactNode;
};

export function DashboardCard({
  title,
  icon: Icon,
  meta,
  action,
  centerContent = false,
  fillHeight = false,
  className,
  children,
}: DashboardCardProps) {
  const { id, expanded, toggle } = useCardExpand();
  const ExpandIcon = expanded ? Minimize2 : Maximize2;
  const centered = expanded && centerContent;

  return (
    <Card
      size="sm"
      // Nama ini dipakai browser untuk menganimasikan kartu dari ukuran kecil ke besar
      style={id ? { viewTransitionName: id } : undefined}
      // card-expanded: tinggi dan ukuran teks diatur di globals.css
      className={cn("gap-3", className, expanded && "card-expanded flex flex-col")}
    >
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Icon className="size-4 shrink-0 text-muted-foreground" />
          {title}
        </CardTitle>
        {/* Layar kecil: keterangan pindah ke bawah judul supaya judul tidak terjepit */}
        {meta && <p className="text-xs text-muted-foreground sm:hidden">{meta}</p>}
        <CardAction className="flex items-center gap-2">
          {meta && <span className="hidden text-xs text-muted-foreground sm:inline">{meta}</span>}
          {/* Berfungsi hanya untuk kartu yang dibungkus ExpandableCard, selain itu tidak berefek */}
          <button
            type="button"
            onClick={toggle}
            aria-label={`${expanded ? "Perkecil" : "Perbesar"} ${title}`}
            className="cursor-pointer text-muted-foreground hover:text-foreground"
          >
            <ExpandIcon className="size-3.5" />
          </button>
          {action}
        </CardAction>
      </CardHeader>
      <CardContent
        className={cn(
          // overflow-y-auto: pengaman kalau layar sangat pendek, isi kartu bisa digulir
          expanded && "flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto",
          centered && "justify-center",
          fillHeight && "flex min-h-0 flex-1 flex-col",
        )}
      >
        {centered ? (
          <div className="mx-auto flex w-full max-w-4xl flex-col gap-8">{children}</div>
        ) : (
          children
        )}
      </CardContent>
    </Card>
  );
}