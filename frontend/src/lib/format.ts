const TIME_ZONE = "Asia/Jakarta";

// Contoh hasil: "Senin, 16 Nov 2026 · 16:35 WIB"
export function formatDateTimeWib(iso: string) {
  const date = new Date(iso);

  const day = new Intl.DateTimeFormat("id-ID", {
    weekday: "long",
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: TIME_ZONE,
  }).format(date);

  const time = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone: TIME_ZONE,
  }).format(date);

  return `${day} · ${time} WIB`;
}
