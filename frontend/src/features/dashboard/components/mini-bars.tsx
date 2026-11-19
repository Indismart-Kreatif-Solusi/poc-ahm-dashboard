import { cn } from "@/lib/utils";

type MiniBarsProps = {
  values: number[];
  highlightCount?: number; // jumlah batang tertinggi yang diberi warna teal
  className?: string;
};

export function MiniBars({ values, highlightCount = 3, className }: MiniBarsProps) {
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const threshold = [...values].sort((a, b) => b - a)[highlightCount - 1] ?? max;

  return (
    <div aria-hidden className={cn("flex items-end gap-1", className)}>
      {values.map((value, index) => (
        <span
          key={index}
          className={cn(
            "flex-1 rounded-sm",
            value >= threshold ? "bg-brand-teal" : "bg-brand-lavender/40",
          )}
          style={{ height: `${25 + (75 * (value - min)) / range}%` }}
        />
      ))}
    </div>
  );
}
