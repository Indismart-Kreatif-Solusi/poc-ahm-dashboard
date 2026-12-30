"use client";

import { useState } from "react";

import { FLOORPLAN_FALLBACK } from "@/features/area-map/constants";

/**
 * Sumber gambar denah, dengan cadangan lokal.
 *
 * `floor_plan.image_url` berasal dari database dan bisa menunjuk ke CDN yang
 * belum tentu bisa dijangkau dari lingkungan saat ini (mis. `cdn.contoh.id`).
 * Bila gambar gagal dimuat, denah diganti aset lokal supaya overlay zona tidak
 * tampil di atas kotak kosong.
 *
 * Hanya URL yang gagal yang disimpan, bukan hasil akhirnya. Dengan begitu
 * `src` tetap bisa dihitung saat render dan otomatis mencoba lagi kalau
 * `imageUrl` berubah setelah refetch (tanpa `useEffect`).
 */
export function useFloorPlanSrc(imageUrl: string | undefined) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);

  const url = imageUrl || FLOORPLAN_FALLBACK;
  const src = failedUrl === url ? FLOORPLAN_FALLBACK : url;

  function onError() {
    setFailedUrl(url);
  }

  return { src, onError };
}
