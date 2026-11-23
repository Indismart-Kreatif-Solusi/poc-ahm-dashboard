import { ArrowDownRight, ArrowUpRight } from "lucide-react";

import { cn } from "@/lib/utils";

type TrendTextProps = {
  value: number; // positif = naik, negatif = turun
  className?: string;
  children: React.ReactNode;
};

export function TrendText({ value, className, children }: TrendTextProps) {
  const Icon = value >= 0 ? ArrowUpRight : ArrowDownRight;

  return (
    <span className={cn("inline-flex items-center gap-1 text-xs font-medium", className)}>
      <Icon className="size-3 shrink-0" />
      {children}
    </span>
  );
}
