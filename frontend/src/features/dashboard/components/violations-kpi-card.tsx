import { Shield } from "lucide-react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { DotSparkline } from "@/features/dashboard/components/dot-sparkline";
import { TrendText } from "@/features/dashboard/components/trend-text";
import type { ViolationsSummary } from "@/features/dashboard/types";
import { VIOLATION_SERIES } from "@/lib/chart-colors";
import { formatDecimal, formatNumber } from "@/lib/format";

export function ViolationsKpiCard({ data }: { data: ViolationsSummary }) {
  // Pelanggaran naik = buruk (merah), turun = baik (hijau)
  const toneClass = data.trendPercent > 0 ? "text-status-danger" : "text-status-safe";

  // Contoh: "Zona terlarang 11 · Lewat batas aman 8"
  const detail = VIOLATION_SERIES.map((series) => `${series.shortLabel} ${data[series.key]}`).join(
    " · ",
  );

  return (
    <DashboardCard title="Pelanggaran Safe Zone" icon={Shield}>
      <div className="flex items-end justify-between gap-4">
        <div>
          <p className="text-2xl font-semibold text-brand-navy tabular-nums">
            {formatNumber(data.total)}
          </p>
          <TrendText value={data.trendPercent} className={`mt-1 ${toneClass}`}>
            {formatDecimal(Math.abs(data.trendPercent))}% vs kemarin
          </TrendText>
        </div>
        <DotSparkline values={data.series} />
      </div>

      <p className="text-xs text-muted-foreground">{detail}</p>
    </DashboardCard>
  );
}
