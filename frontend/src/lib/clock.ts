/** Tanggal hari ini (WIB) format YYYY-MM-DD untuk `start_date` / `end_date`. */
export function todayWib(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(new Date());
}
