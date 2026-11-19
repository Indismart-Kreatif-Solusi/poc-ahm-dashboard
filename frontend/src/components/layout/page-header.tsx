"use client";

import { Plus } from "lucide-react";

import { InitialsAvatar } from "@/components/shared/initials-avatar";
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

  const { header, team } = data;

  return (
    <header className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
      <div className="min-w-0">
        <h1 className="text-xl font-semibold text-brand-navy sm:text-2xl">{header.title}</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          {header.description} {formatDateTimeWib(header.updatedAt)}
        </p>
      </div>

      <div className="flex shrink-0 items-center gap-1">
        <div className="flex -space-x-1">
          {team.map((member) => (
            <InitialsAvatar
              key={member.initials}
              initials={member.initials}
              className="size-7 text-[10px] ring-2 ring-card"
            />
          ))}
        </div>
        {/* Visual saja, belum ada fungsi */}
        <button
          type="button"
          aria-label="Tambah anggota"
          className="flex size-7 items-center justify-center rounded-full border bg-card text-muted-foreground hover:bg-muted"
        >
          <Plus className="size-4" />
        </button>
      </div>
    </header>
  );
}
