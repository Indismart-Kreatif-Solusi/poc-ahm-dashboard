import { cn } from "@/lib/utils";

type MiniBarsProps = {
  values: number[];
  highlightCount?: number; // jumlah batang tertinggi yang diberi warna teal
  maxBars?: number; // batang terakhir yang ditampilkan (data 15 menit bisa sangat banyak)
  className?: string;
};

/**
 * Grafik batang mini untuk KPI.
 *
 * Data 15 menit sehari berisi ±43 titik; menampilkannya semua di wadah ±144 px
 * membuat lebar tiap batang (dan gap-nya) habis, sehingga batang tidak terlihat.
 * Karena itu hanya `maxBars` titik terakhir yang digambar — tren terbaru tetap
 * terbaca dan batangnya tetap punya lebar.
 */
export function MiniBars({
  values,
  highlightCount = 3,
  maxBars = 14,
  className,
}: MiniBarsProps) {
  const shown = values.length > maxBars ? values.slice(-maxBars) : values;

  if (shown.length === 0) return null;

  const min = Math.min(...shown);
  const max = Math.max(...shown);
  const range = max - min || 1;
  const threshold = [...shown].sort((a, b) => b - a)[highlightCount - 1] ?? max;

  return (
    <div aria-hidden className={cn("flex items-end gap-[3px]", className)}>
      {shown.map((value, index) => (
        <span
          key={index}
          className={cn(
            "min-w-0 flex-1 rounded-sm",
            value >= threshold ? "bg-brand-teal" : "bg-brand-lavender/40",
          )}
          style={{ height: `${25 + (75 * (value - min)) / range}%` }}
        />
      ))}
    </div>
  );
}
