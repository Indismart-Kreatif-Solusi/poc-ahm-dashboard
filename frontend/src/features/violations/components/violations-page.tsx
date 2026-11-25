"use client";

import { useState } from "react";

import { useAreaFilter } from "@/features/dashboard/components/area-filter-provider";
import { ViolationRankCard } from "@/features/violations/components/violation-rank-card";
import { ViolationSnapshotGallery } from "@/features/violations/components/violation-snapshot-gallery";
import { ViolationsKpiGrid } from "@/features/violations/components/violations-kpi-grid";
import { ViolationsVsEntriesChart } from "@/features/violations/components/violations-vs-entries-chart";
import type { Period } from "@/lib/api";

// Periode default halaman, sesuai Figma ("Hari ini").
const DEFAULT_PERIOD: Period = "today";

/**
 * Isi halaman Pelanggaran Safe Zone.
 *
 * Satu `period` dipakai bersama seluruh kartu: keempat KPI berasal dari satu
 * response V1, jadi kalau tiap kartu punya periode sendiri angkanya bisa tidak
 * sinkron. Filter area tetap dari chip di atas halaman.
 */
export function ViolationsPage() {
  const { areaId } = useAreaFilter();
  const [period, setPeriod] = useState<Period>(DEFAULT_PERIOD);

  const params = { zoneId: areaId };

  return (
    <div className="space-y-3">
      <ViolationsKpiGrid params={params} period={period} onPeriodChange={setPeriod} />

      {/* Baris kedua: chart lebar, peringkat zona di kanan (Figma). */}
      <div className="grid gap-3 xl:grid-cols-[2.6fr_1fr]">
        <ViolationsVsEntriesChart params={params} period={period} onPeriodChange={setPeriod} />
        <ViolationRankCard
          title="Pelanggaran per Zona"
          groupBy="zone"
          params={params}
          period={period}
          onPeriodChange={setPeriod}
        />
      </div>

      {/* Baris ketiga: galeri snapshot, peringkat kamera di kanan. */}
      <div className="grid gap-3 xl:grid-cols-[2.6fr_1fr]">
        <ViolationSnapshotGallery zoneId={areaId} />
        <ViolationRankCard
          title="Pelanggaran per Kamera"
          groupBy="camera"
          params={params}
          period={period}
          onPeriodChange={setPeriod}
        />
      </div>
    </div>
  );
}
