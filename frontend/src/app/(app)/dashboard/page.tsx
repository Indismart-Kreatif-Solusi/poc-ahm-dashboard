import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { AreaFilterBar } from "@/features/dashboard/components/area-filter-bar";
import { AreaFilterProvider } from "@/features/dashboard/components/area-filter-provider";
import { KpiCards } from "@/features/dashboard/components/kpi-cards";
import { OccupancyCompositionCard } from "@/features/occupancy/components/occupancy-composition-card";
import { ViolationsHourlyChart } from "@/features/violations/components/violations-hourly-chart";

export const metadata: Metadata = {
  title: "Dashboard | AHM Safety Dashboard",
};

export default function DashboardPage() {
  return (
    <AreaFilterProvider>
      <div className="space-y-6">
        <PageHeader />
        <KpiCards />
        <AreaFilterBar />

        {/* Baris tengah: sama lebar di 1280-1535 px, grafik 3/5 dan donut 2/5 di ≥ 1536 px, bertumpuk di bawah 1280 px */}
        <div className="grid gap-4 xl:grid-cols-2 2xl:grid-cols-5">
          <div className="min-w-0 2xl:col-span-3">
            <ViolationsHourlyChart />
          </div>
          <div className="min-w-0 2xl:col-span-2">
            <OccupancyCompositionCard />
          </div>
        </div>
      </div>
    </AreaFilterProvider>
  );
}
