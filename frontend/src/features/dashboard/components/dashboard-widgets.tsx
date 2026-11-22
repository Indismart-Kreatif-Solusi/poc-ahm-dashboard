"use client";

import type { ComponentType, CSSProperties } from "react";

import { ExpandableCard, useExpandedCardId } from "@/components/shared/expandable-card";
import { AreaMapCard } from "@/features/area-map/components/area-map-card";
import {
  isKpiCardId,
  OccupancyKpi,
  ViolationsKpi,
} from "@/features/dashboard/components/kpi-cards";
import { LivePeopleKpiCard } from "@/features/dashboard/components/live-people-kpi-card";
import { DetectionHistoryCard } from "@/features/detection-history/components/detection-history-card";
import { OccupancyCompositionCard } from "@/features/occupancy/components/occupancy-composition-card";
import { OccupancyPredictionCard } from "@/features/prediction/components/occupancy-prediction-card";
import { ViolationsHourlyChart } from "@/features/violations/components/violations-hourly-chart";
import { cn } from "@/lib/utils";

const WIDGETS = {
  kpiOccupancy: OccupancyKpi,
  kpiLivePeople: LivePeopleKpiCard,
  kpiViolations: ViolationsKpi,
  violations: ViolationsHourlyChart,
  composition: OccupancyCompositionCard,
  areaMap: AreaMapCard,
  prediction: OccupancyPredictionCard,
  detections: DetectionHistoryCard,
} satisfies Record<string, ComponentType>;

type WidgetId = keyof typeof WIDGETS;

const isWidgetId = (id: string): id is WidgetId => id in WIDGETS;

function Widget({ id, className }: { id: WidgetId; className?: string }) {
  const Component = WIDGETS[id];

  return (
    <div className={cn("min-w-0", className)}>
      <ExpandableCard id={id}>
        <Component />
      </ExpandableCard>
    </div>
  );
}

export function DashboardWidgets() {
  const expandedId = useExpandedCardId();

  // Mode diperbesar: satu kartu memenuhi area di bawah filter
  if (expandedId && isWidgetId(expandedId)) {
    // Tinggi yang dipakai di atas kartu: header + filter saja untuk KPI, ditambah baris KPI untuk kartu lain
    const offset = isKpiCardId(expandedId) ? "13rem" : "21rem";

    return (
      <div style={{ "--expanded-offset": offset } as CSSProperties}>
        <Widget id={expandedId} />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Baris tengah: sama lebar di 1280-1535 px, grafik 3/5 dan donut 2/5 di ≥ 1536 px, bertumpuk di bawah 1280 px */}
      <div className="grid gap-4 xl:grid-cols-2 2xl:grid-cols-[1.7fr_1fr]">
        <Widget id="violations" />
        <Widget id="composition" />
      </div>

      {/* Baris bawah: Peta + Prediksi sebaris di ≥ 1280 px, History di bawahnya; tiga kolom sesuai Figma di ≥ 1536 px */}
      <div className="grid gap-4 xl:grid-cols-2 2xl:grid-cols-[1.08fr_1fr_1.2fr]">
        <Widget id="areaMap" />
        <Widget id="prediction" />
        <Widget id="detections" className="xl:col-span-2 2xl:col-span-1" />
      </div>
    </div>
  );
}