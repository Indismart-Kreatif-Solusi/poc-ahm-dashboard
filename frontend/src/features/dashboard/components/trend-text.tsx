import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";

import { cn } from "@/lib/utils";

type TrendTextProps = {
  /** positif = naik, negatif = turun, `null` = belum ada pembanding. */
  value: number | null;
  className?: string;
  children: React.ReactNode;
};

export function TrendText({ value, className, children }: TrendTextProps) {
  // Backend mengirim `null` saat belum ada data pembanding (mis. periode
  // sebelumnya kosong). Jangan pura-pura jadi 0% — tampilkan garis datar.
  const Icon = value === null ? Minus : value >= 0 ? ArrowUpRight : ArrowDownRight;

  return (
    <span className={cn("inline-flex items-center gap-1 text-xs font-medium", className)}>
      <Icon className="size-3 shrink-0" />
      {children}
    </span>
  );
}
