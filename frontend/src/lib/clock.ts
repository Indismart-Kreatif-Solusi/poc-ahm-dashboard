import { USE_MOCK } from "@/lib/constants";

/**
 * Semua data mock dibekukan pada 16 Nov 2026 16:35 WIB (lihat `app-shell.json`).
 * Supaya "hari ini" dan "baru saja" tetap masuk akal saat USE_MOCK=true,
 * waktu acuan di mode mock memakai titik itu; di mode API memakai jam sekarang.
 */
const MOCK_NOW = "2026-11-16T16:35:30+07:00";

export function referenceNow(): Date {
  return USE_MOCK ? new Date(MOCK_NOW) : new Date();
}

/** Tanggal hari ini (WIB) format YYYY-MM-DD untuk `start_date` / `end_date`. */
export function todayWib(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(referenceNow());
}
