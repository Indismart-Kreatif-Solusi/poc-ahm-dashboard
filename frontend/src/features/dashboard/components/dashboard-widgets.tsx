"use client";

import type { ComponentType } from "react";

import { AreaMapCard } from "@/features/area-map/components/area-map-card";
import { OccupancyKpi, ViolationsKpi } from "@/features/dashboard/components/kpi-cards";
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

function Widget({ id, className }: { id: WidgetId; className?: string }) {
  const Component = WIDGETS[id];

  return (
    <div className={cn("min-w-0", className)}>
      <Component />
    </div>
  );
}

export function DashboardWidgets() {
  return (
    <div className="space-y-3">
      {/* Baris tengah: grafik 3/5 dan donut 2/5 di ≥ 1536 px, sama lebar di 1280-1535 px,
          bertumpuk di bawah 1280 px */}
      <div className="grid gap-3 xl:grid-cols-2 2xl:grid-cols-[1.7fr_1fr]">
        <Widget id="violations" />
        <Widget id="composition" />
      </div>

      {/* Baris bawah sesuai Figma: Peta + Prediksi sebaris di ≥ 1280 px,
          lalu History Deteksi selebar penuh di bawahnya (7 kolom butuh lebar). */}
      <div className="grid gap-3 xl:grid-cols-2">
        <Widget id="areaMap" />
        <Widget id="prediction" />
      </div>
      <Widget id="detections" />
    </div>
  );
}
