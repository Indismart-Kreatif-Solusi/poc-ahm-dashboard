import { cn } from "@/lib/utils";

type DotSparklineProps = {
  values: number[];
  className?: string;
};

const WIDTH = 140;
const HEIGHT = 40;
const PADDING = 4;

export function DotSparkline({ values, className }: DotSparklineProps) {
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const average = values.reduce((sum, value) => sum + value, 0) / values.length;
  const step = values.length > 1 ? (WIDTH - PADDING * 2) / (values.length - 1) : 0;

  return (
    <svg
      aria-hidden
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      className={cn("h-10 w-36 shrink-0", className)}
    >
      {values.map((value, index) => (
        <circle
          key={index}
          cx={PADDING + index * step}
          cy={HEIGHT - PADDING - ((value - min) / range) * (HEIGHT - PADDING * 2)}
          r={2}
          className={value >= average ? "fill-brand-teal" : "fill-brand-ungu"}
        />
      ))}
    </svg>
  );
}
