import { AlertCircle } from "lucide-react";

import { Button } from "@/components/ui/button";

/** Pesan error di dalam card, dengan tombol coba lagi. */
export function CardError({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-lg bg-status-danger/5 px-4 py-6 text-center">
      <AlertCircle className="size-5 text-status-danger" />
      <p className="text-xs text-foreground/80">{error.message || "Gagal memuat data"}</p>
      {onRetry && (
        <Button size="xs" variant="outline" onClick={onRetry}>
          Coba lagi
        </Button>
      )}
    </div>
  );
}
