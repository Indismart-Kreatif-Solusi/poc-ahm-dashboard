"use client";

import { APP_SHELL } from "@/features/app-shell/constants";
import { useNow } from "@/features/live-view/hooks/use-now";
import { formatDateTimeWib } from "@/lib/format";

type PageHeaderProps = {
  /** Judul halaman. Kosong = judul default Dashboard. */
  title?: string;
  /** Keterangan di bawah judul. Kosong = keterangan default Dashboard. */
  description?: string;
  /** `false` = sembunyikan jam browser (mis. halaman Pengaturan). */
  showUpdatedAt?: boolean;
};

export function PageHeader({ title, description, showUpdatedAt = true }: PageHeaderProps = {}) {
  const now = useNow();

  const text = description ?? APP_SHELL.header.description;

  // Sesuai Figma revisi: hanya judul dan keterangan, tanpa avatar tim / tombol tambah.
  return (
    <header className="min-w-0">
      <h1 className="text-xl font-semibold text-brand-navy sm:text-2xl">
        {title ?? APP_SHELL.header.title}
      </h1>
      <p className="mt-1 text-sm text-muted-foreground">
        {showUpdatedAt && now ? `${text} ${formatDateTimeWib(now.toISOString())}` : text}
      </p>
    </header>
  );
}
