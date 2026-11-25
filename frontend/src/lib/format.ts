const TIME_ZONE = "Asia/Jakarta";

// Timestamp kontrak selalu ISO 8601 dengan offset +07:00, jadi jam WIB
// bisa dibaca langsung dari string tanpa konversi zona waktu.
// Contoh: "2026-11-16T16:35:00+07:00" menjadi "16:35"
export function formatClock(iso: string) {
  return iso.slice(11, 16);
}

// Contoh: "2026-11-16T16:35:02+07:00" menjadi "16:35:02"
export function formatClockSeconds(iso: string) {
  return iso.slice(11, 19);
}

// Contoh: "2026-11-16T16:35:02+07:00" menjadi "16 Nov 2026 · 16:35:02"
export function formatDateTimeSeconds(iso: string) {
  const date = new Date(iso);

  const day = new Intl.DateTimeFormat("id-ID", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: TIME_ZONE,
  }).format(date);

  return `${day} · ${iso.slice(11, 19)}`;
}

// Contoh: "2026-11-16" menjadi "16 Nov 2026"
export function formatDateOnly(isoDate: string) {
  if (!isoDate) return "";

  return new Intl.DateTimeFormat("id-ID", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: TIME_ZONE,
  }).format(new Date(`${isoDate}T00:00:00+07:00`));
}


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
