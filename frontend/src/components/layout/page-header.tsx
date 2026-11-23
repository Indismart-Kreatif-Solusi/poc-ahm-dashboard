"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { useAppShell } from "@/features/app-shell/hooks/use-app-shell";
import { formatDateTimeWib } from "@/lib/format";

export function PageHeader() {
  const { data } = useAppShell();

  if (!data) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-8 w-72" />
        <Skeleton className="h-4 w-full max-w-xl" />
      </div>
    );
  }

  const { header } = data;

  // Sesuai Figma revisi: hanya judul dan keterangan, tanpa avatar tim / tombol tambah.
  return (
    <header className="min-w-0">
      <h1 className="text-xl font-semibold text-brand-navy sm:text-2xl">{header.title}</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        {header.description} {formatDateTimeWib(header.updatedAt)}
      </p>
    </header>
  );
}
