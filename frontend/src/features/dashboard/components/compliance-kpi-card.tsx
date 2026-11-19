import { ShieldCheck } from "lucide-react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { TrendText } from "@/features/dashboard/components/trend-text";
import type { ComplianceSummary } from "@/features/dashboard/types";
import { formatDecimal, formatNumber } from "@/lib/format";

export function ComplianceKpiCard({ data }: { data: ComplianceSummary }) {
  const gap = data.rate - data.target;
  const belowTarget = gap < 0;

  return (
    <DashboardCard title="Safe Zone Compliance Rate" icon={ShieldCheck}>
      <p className="flex items-baseline gap-2">
        <span className="text-2xl font-semibold text-brand-navy tabular-nums">
          {formatDecimal(data.rate)}%
        </span>
        <span className="text-xs text-muted-foreground">target ≥ {data.target}%</span>
      </p>

      <div
        role="progressbar"
        aria-label="Compliance rate"
        aria-valuenow={data.rate}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-2 overflow-hidden rounded-full bg-muted"
      >
        <div
          className="h-full rounded-full bg-brand-ungu"
          style={{ width: `${Math.min(data.rate, 100)}%` }}
        />
      </div>

      <TrendText value={gap} className={belowTarget ? "text-status-warning" : "text-status-safe"}>
        {formatDecimal(Math.abs(gap))} poin di {belowTarget ? "bawah" : "atas"} target ·{" "}
        {formatNumber(data.compliant)}/{formatNumber(data.total)} patuh
      </TrendText>
    </DashboardCard>
  );
}
