import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { ExpandableCardsProvider } from "@/components/shared/expandable-card";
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
      <ExpandableCardsProvider>
        <div className="space-y-4">
            <div className="pb-2">
            <PageHeader />
          </div>
          <KpiCards />
          <AreaFilterBar />
          <DashboardWidgets />
        </div>
      </ExpandableCardsProvider>
    </AreaFilterProvider>
  );
}