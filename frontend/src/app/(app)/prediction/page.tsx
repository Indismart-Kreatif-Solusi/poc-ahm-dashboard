import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { AreaFilterBar } from "@/features/dashboard/components/area-filter-bar";
import { AreaFilterProvider } from "@/features/dashboard/components/area-filter-provider";
import { PredictionPage } from "@/features/prediction/components/prediction-page";

export const metadata: Metadata = {
  title: "Prediksi | AHM Safety Dashboard",
};

export default function PredictionRoute() {
  return (
    <AreaFilterProvider>
      <div className="space-y-3">
        <div className="pb-1">
          <PageHeader
            title="Prediksi Okupansi"
            description="Perkiraan isi zona dari pola historis arus masuk & keluar, dibanding kapasitas."
          />
        </div>
        <AreaFilterBar />
        <PredictionPage />
      </div>
    </AreaFilterProvider>
  );
}
