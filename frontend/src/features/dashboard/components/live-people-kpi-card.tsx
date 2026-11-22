"use client";

import { Activity } from "lucide-react";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { useCardExpand } from "@/components/shared/expandable-card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useAreaMap } from "@/features/area-map/hooks/use-area-map";
import { useAreaFilter } from "@/features/dashboard/components/area-filter-provider";
import { MiniBars } from "@/features/dashboard/components/mini-bars";
import { TrendText } from "@/features/dashboard/components/trend-text";
import { ALL_AREAS_LABEL } from "@/features/dashboard/constants";
import { useLivePeople } from "@/features/dashboard/hooks/use-live-people";
import { formatDecimal, formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

const ALL_VALUE = "all";

export function LivePeopleKpiCard() {
  const { areaId, setAreaId } = useAreaFilter();
  const { data, isError } = useLivePeople(areaId);
  const { data: areaMap } = useAreaMap();
  const { expanded } = useCardExpand();

  const areaSelect = (
    <Select
      value={areaId === null ? ALL_VALUE : String(areaId)}
      onValueChange={(value) => setAreaId(value === ALL_VALUE ? null : Number(value))}
    >
      <SelectTrigger size="sm" aria-label="Pilih area" className="text-xs data-[size=sm]:h-6">
        <SelectValue />
      </SelectTrigger>
      <SelectContent position="popper" align="end">
        <SelectItem value={ALL_VALUE}>{ALL_AREAS_LABEL}</SelectItem>
        {areaMap?.zones.map((zone) => (
          <SelectItem key={zone.id} value={String(zone.id)}>
            {zone.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );

  return (
    <DashboardCard title="Live People Count" icon={Activity} action={areaSelect} centerContent>
      {isError && <p className="text-sm text-status-danger">Gagal memuat data live count.</p>}
      {!data && !isError && <Skeleton className="h-20 w-full" />}

      {data && (
        <>
          <div className="flex items-end justify-between gap-4">
            <div>
              <p className="text-2xl font-semibold text-brand-navy tabular-nums">
                {formatNumber(data.count)}
              </p>
              <TrendText
                value={data.trendPercent}
                className={`mt-1 ${data.trendPercent >= 0 ? "text-brand-teal" : "text-muted-foreground"}`}
              >
                {formatDecimal(Math.abs(data.trendPercent))}% ({data.trendWindowMinutes} mnt)
              </TrendText>
            </div>
            <MiniBars
              values={data.series}
              className={cn("h-12 w-32 shrink-0", expanded && "h-28 w-72")}
            />
          </div>

          <p className="text-xs text-muted-foreground">
            Puncak hari ini {formatNumber(data.peakCount)} orang · {data.peakTime}
          </p>
        </>
      )}
    </DashboardCard>
  );
}
