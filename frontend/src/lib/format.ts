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
const LOCALE = "id-ID";

// Contoh: 1248 menjadi "1.248"
export function formatNumber(value: number) {
  return new Intl.NumberFormat(LOCALE).format(value);
}

// Contoh: 94.2 menjadi "94,2" dan 12 menjadi "12"
export function formatDecimal(value: number, maxFractionDigits = 1) {
  return new Intl.NumberFormat(LOCALE, { maximumFractionDigits: maxFractionDigits }).format(value);
}

// Contoh: 33 menjadi "33,0" dan 48.6486 menjadi "48,6"
export function formatPercent(value: number) {
  return new Intl.NumberFormat(LOCALE, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(value);
}
