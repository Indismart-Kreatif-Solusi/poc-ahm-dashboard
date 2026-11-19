import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { ViewToolbar } from "@/components/layout/view-toolbar";

export const metadata: Metadata = {
  title: "Dashboard | AHM Safety Dashboard",
};

export default function DashboardPage() {
  return (
    <div className="space-y-6">
      <PageHeader />
      <ViewToolbar />
    </div>
  );
}
