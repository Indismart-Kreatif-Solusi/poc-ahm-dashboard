export type DetectionStatus = "open" | "processing" | "done";

export type Detection = {
  id: string;
  time: string; // contoh: "16:31"
  area: string;
  type: string; // jenis deteksi
  detail: string; // teks tampilan di kolom Okupansi, contoh: "92%" atau "2 orang"
  camera: string;
  status: DetectionStatus;
};

export type DetectionHistory = {
  totalToday: number; // total pelanggaran hari ini, bukan panjang items
  items: Detection[]; // hanya yang terbaru
};