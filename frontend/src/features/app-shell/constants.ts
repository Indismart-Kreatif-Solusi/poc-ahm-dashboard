/**
 * Identitas aplikasi dan teks header default (Dashboard).
 *
 * Endpoint `/app-shell` tidak ada di kontrak backend, jadi teks statis ini
 * disimpan di frontend. Timestamp header memakai jam browser (lihat PageHeader).
 */
export const APP_SHELL = {
  appName: "AHM Safety",
  appSubtitle: "Command Center",
  header: {
    title: "Laporan Keselamatan & Okupansi",
    description:
      "Pantau okupansi area, pelanggaran safe zone, dan prediksi kepadatan secara real-time.",
  },
} as const;
