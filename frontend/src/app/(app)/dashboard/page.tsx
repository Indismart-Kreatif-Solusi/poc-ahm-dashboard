import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { ViewToolbar } from "@/components/layout/view-toolbar";
import { KpiCards } from "@/features/dashboard/components/kpi-cards";

export const metadata: Metadata = {
  title: "Dashboard | AHM Safety Dashboard",
};

export default function DashboardPage() {
  return (
    <div className="space-y-6">
      <PageHeader />
      <KpiCards />
      <ViewToolbar />
    </div>
  );
}
