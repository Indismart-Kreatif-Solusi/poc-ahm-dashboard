import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { AreaFilterBar } from "@/features/dashboard/components/area-filter-bar";
import { AreaFilterProvider } from "@/features/dashboard/components/area-filter-provider";
import { ViolationsPage } from "@/features/violations/components/violations-page";

export const metadata: Metadata = {
  title: "Pelanggaran | AHM Safety Dashboard",
};

export default function ViolationsRoute() {
  return (
    <AreaFilterProvider>
      <div className="space-y-3">
        <div className="pb-1">
          <PageHeader
            title="Pelanggaran Safe Zone"
            description="Rekap pelanggaran per waktu, zona, dan kamera beserta snapshot-nya."
          />
        </div>
        <AreaFilterBar />
        <ViolationsPage />
      </div>
    </AreaFilterProvider>
  );
}
