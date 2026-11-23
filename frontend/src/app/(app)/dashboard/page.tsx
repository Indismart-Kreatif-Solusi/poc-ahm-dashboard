import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { AreaFilterBar } from "@/features/dashboard/components/area-filter-bar";
import { AreaFilterProvider } from "@/features/dashboard/components/area-filter-provider";
import { DashboardWidgets } from "@/features/dashboard/components/dashboard-widgets";
import { KpiCards } from "@/features/dashboard/components/kpi-cards";

export const metadata: Metadata = {
  title: "Dashboard | AHM Safety Dashboard",
};

export default function DashboardPage() {
  return (
    <AreaFilterProvider>
      <div className="space-y-3">
        <div className="pb-1">
          <PageHeader />
        </div>
        <KpiCards />
        <AreaFilterBar />
        <DashboardWidgets />
      </div>
    </AreaFilterProvider>
  );
}
