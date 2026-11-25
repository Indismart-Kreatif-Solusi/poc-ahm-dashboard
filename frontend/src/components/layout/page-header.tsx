"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { useAppShell } from "@/features/app-shell/hooks/use-app-shell";
import { formatDateTimeWib } from "@/lib/format";

type PageHeaderProps = {
  /** Judul halaman. Kosong = judul default dari app-shell (Dashboard). */
  title?: string;
  /** Keterangan di bawah judul. Kosong = keterangan default dari app-shell. */
  description?: string;
  /** `false` = sembunyikan timestamp dari app-shell (mis. halaman Pengaturan). */
  showUpdatedAt?: boolean;
};

export function PageHeader({ title, description, showUpdatedAt = true }: PageHeaderProps = {}) {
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
  const text = description ?? header.description;

  // Sesuai Figma revisi: hanya judul dan keterangan, tanpa avatar tim / tombol tambah.
  return (
    <header className="min-w-0">
      <h1 className="text-xl font-semibold text-brand-navy sm:text-2xl">{title ?? header.title}</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        {showUpdatedAt ? `${text} ${formatDateTimeWib(header.updatedAt)}` : text}
      </p>
    </header>
  );
}
