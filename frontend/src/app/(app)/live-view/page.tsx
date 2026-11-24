import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { AreaFilterBar } from "@/features/dashboard/components/area-filter-bar";
import { AreaFilterProvider } from "@/features/dashboard/components/area-filter-provider";
import { LiveViewContent } from "@/features/live-view/components/live-view-content";

export const metadata: Metadata = {
  title: "Live View Deteksi | AHM Safety Dashboard",
};

export default function LiveViewPage() {
  return (
    <AreaFilterProvider>
      <div className="space-y-3">
        <div className="pb-1">
          <PageHeader
            title="Live View Deteksi"
            description="Pantau tayangan kamera dan pelanggaran safe zone terbaru, serta kelola data kamera & zona."
          />
        </div>
        <AreaFilterBar />
        <LiveViewContent />
      </div>
    </AreaFilterProvider>
  );
}
