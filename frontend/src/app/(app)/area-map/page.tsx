import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { AreaMapPage } from "@/features/area-map/components/area-map-page";
import { AreaFilterBar } from "@/features/dashboard/components/area-filter-bar";
import { AreaFilterProvider } from "@/features/dashboard/components/area-filter-provider";

export const metadata: Metadata = {
  title: "Peta Area | AHM Safety Dashboard",
};

export default function AreaMapRoute() {
  return (
    <AreaFilterProvider>
      <div className="space-y-4">
        <div className="pb-2">
          <PageHeader
            title="Peta Area"
            description="Denah parkir dengan posisi zona dan kamera, beserta isi tiap zona saat ini."
          />
        </div>
        <AreaFilterBar />
        <AreaMapPage />
      </div>
    </AreaFilterProvider>
  );
}
