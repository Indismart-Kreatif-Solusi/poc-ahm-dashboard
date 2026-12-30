"use client";

import { useState } from "react";

import { useAreaFilter } from "@/features/dashboard/components/area-filter-provider";
import { PredictionKpiGrid } from "@/features/prediction/components/prediction-kpi-grid";
import { PredictionVsActualChart } from "@/features/prediction/components/prediction-vs-actual-chart";
import { PredictionZoneTable } from "@/features/prediction/components/prediction-zone-table";
import type { Period } from "@/lib/api";

// Periode default halaman, sesuai Figma ("Hari ini").
const DEFAULT_PERIOD: Period = "today";

/**
 * Isi halaman Prediksi Okupansi.
 *
 * Satu `period` dipakai bersama seluruh kartu: kedua KPI, chart, dan tabel
 * berasal dari tanggal yang sama, jadi angka puncaknya selalu konsisten
 * (pola yang sama dengan halaman Okupansi dan Pelanggaran).
 */
export function PredictionPage() {
  const { areaId } = useAreaFilter();
  const [period, setPeriod] = useState<Period>(DEFAULT_PERIOD);

  const params = { zoneId: areaId };

  return (
    <div className="space-y-3">
      <PredictionKpiGrid params={params} period={period} onPeriodChange={setPeriod} />

      <PredictionVsActualChart params={params} period={period} onPeriodChange={setPeriod} />

      <PredictionZoneTable params={params} period={period} onPeriodChange={setPeriod} />
    </div>
  );
}
