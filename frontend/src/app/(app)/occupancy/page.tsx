import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { AreaFilterBar } from "@/features/dashboard/components/area-filter-bar";
import { AreaFilterProvider } from "@/features/dashboard/components/area-filter-provider";
import { OccupancyPage } from "@/features/occupancy/components/occupancy-page";

export const metadata: Metadata = {
  title: "Okupansi | AHM Safety Dashboard",
};

export default function OccupancyRoute() {
  return (
    <AreaFilterProvider>
      <div className="space-y-3">
        <div className="pb-1">
          <PageHeader
            title="Okupansi Zona"
            description="Isi zona saat ini (arus masuk – keluar) dibanding kapasitas tiap zona."
          />
        </div>
        <AreaFilterBar />
        <OccupancyPage />
      </div>
    </AreaFilterProvider>
  );
}
