"use client";

import { useState } from "react";
import { LayoutGrid, ListFilter } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useAppShell } from "@/features/app-shell/hooks/use-app-shell";
import { cn } from "@/lib/utils";

export function ViewToolbar() {
  const { data } = useAppShell();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  if (!data) {
    return <Skeleton className="h-10 w-full max-w-md" />;
  }

  // Tab pertama aktif kalau belum ada yang dipilih
  const activeId = selectedId ?? data.viewTabs[0]?.id;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div
        role="tablist"
        aria-label="Tampilan halaman"
        className="inline-flex max-w-full overflow-x-auto rounded-lg bg-muted p-1"
      >
        {data.viewTabs.map((tab) => {
          const active = tab.id === activeId;

          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setSelectedId(tab.id)}
              className={cn(
                "rounded-md px-3 py-1.5 text-sm font-medium whitespace-nowrap transition-colors",
                active
                  ? "bg-card text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Visual saja, belum ada fungsi */}
      <div className="flex items-center gap-1">
        <Button variant="ghost" size="sm">
          <LayoutGrid />
          Widgets
        </Button>
        <Button variant="ghost" size="sm">
          <ListFilter />
          Filter
        </Button>
      </div>
    </div>
  );
}
