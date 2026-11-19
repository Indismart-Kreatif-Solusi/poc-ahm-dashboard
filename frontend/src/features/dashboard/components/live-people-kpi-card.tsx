import { Activity } from "lucide-react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { MiniBars } from "@/features/dashboard/components/mini-bars";
import { TrendText } from "@/features/dashboard/components/trend-text";
import type { LivePeopleSummary } from "@/features/dashboard/types";
import { formatDecimal, formatNumber } from "@/lib/format";

export function LivePeopleKpiCard({ data }: { data: LivePeopleSummary }) {
  return (
    <DashboardCard title="Live People Count" icon={Activity}>
      <div className="flex items-end justify-between gap-4">
        <div>
          <p className="text-2xl font-semibold text-brand-navy tabular-nums">
            {formatNumber(data.count)}
          </p>
          <TrendText value={data.trendPercent} className="mt-1 text-brand-teal">
            {formatDecimal(Math.abs(data.trendPercent))}% ({data.trendWindowMinutes} mnt)
          </TrendText>
        </div>
        <MiniBars values={data.series} className="h-12 w-24 shrink-0 2xl:w-32" />
      </div>

      <p className="text-xs text-muted-foreground">
        Puncak hari ini {formatNumber(data.peakCount)} orang · {data.peakTime}
      </p>
    </DashboardCard>
  );
}
