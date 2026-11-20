import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { ViewToolbar } from "@/components/layout/view-toolbar";
import { KpiCards } from "@/features/dashboard/components/kpi-cards";
import { OccupancyCompositionCard } from "@/features/occupancy/components/occupancy-composition-card";
import { ViolationsHourlyChart } from "@/features/violations/components/violations-hourly-chart";

export const metadata: Metadata = {
  title: "Dashboard | AHM Safety Dashboard",
};

export default function DashboardPage() {
  return (
    <div className="space-y-6">
      <PageHeader />
      <KpiCards />
      <ViewToolbar />

      {/* Baris tengah: grafik 3/5 lebar, donut 2/5 lebar, bertumpuk di bawah 1280 px */}
      <div className="grid gap-4 xl:grid-cols-5">
        <div className="min-w-0 xl:col-span-3">
          <ViolationsHourlyChart />
        </div>
        <div className="min-w-0 xl:col-span-2">
          <OccupancyCompositionCard />
        </div>
      </div>
    </div>
  );
}
