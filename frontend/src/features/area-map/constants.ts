/**
 * Denah cadangan saat `floor_plan.image_url` dari backend gagal dimuat.
 *
 * Ukurannya 1201x1101, sama dengan `floor_plan.width/height` di database,
 * supaya koordinat zona (persen) tetap pas di atas gambar.
 */
export const FLOORPLAN_FALLBACK = "/images/floorplan-parking-lot.png";
