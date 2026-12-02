"use client";

import { useState } from "react";

import { useAreaFilter } from "@/features/dashboard/components/area-filter-provider";
import { OccupancyDetectionLogCard } from "@/features/occupancy/components/occupancy-detection-log-card";
import { OccupancyFlowChart } from "@/features/occupancy/components/occupancy-flow-chart";
import { OccupancyKpiGrid } from "@/features/occupancy/components/occupancy-kpi-grid";
import { OccupancyZoneTable } from "@/features/occupancy/components/occupancy-zone-table";
import type { Period } from "@/lib/api";

// Periode default halaman, sesuai Figma ("Hari ini").
const DEFAULT_PERIOD: Period = "today";

/**
 * Isi halaman Okupansi Zona.
 *
 * Satu `period` dipakai bersama seluruh kartu: keempat KPI, tabel zona, log
 * deteksi, dan grafik arus berasal dari rentang waktu yang sama, jadi angkanya
 * tidak saling bertentangan (pola yang sama dengan halaman Pelanggaran).
 * Filter area tetap dari chip di atas halaman.
 */
export function OccupancyPage() {
  const { areaId } = useAreaFilter();
  const [period, setPeriod] = useState<Period>(DEFAULT_PERIOD);

  const params = { zoneId: areaId };

  return (
    <div className="space-y-3">
      <OccupancyKpiGrid params={params} period={period} onPeriodChange={setPeriod} />

      {/* Baris kedua: tabel zona lebar, log deteksi di kanan (Figma). */}
      <div className="grid gap-3 xl:grid-cols-[2.6fr_1fr]">
        <OccupancyZoneTable params={params} period={period} onPeriodChange={setPeriod} />
        <OccupancyDetectionLogCard params={params} period={period} onPeriodChange={setPeriod} />
      </div>

      {/* Baris ketiga: grafik arus selebar halaman. */}
      <OccupancyFlowChart params={params} period={period} onPeriodChange={setPeriod} />
    </div>
  );
}
