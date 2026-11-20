// Satu-satunya tempat warna chart, mengikuti Color Guide AHM
export const VIOLATION_SERIES = [
  { key: "noPpe", label: "Tanpa APD", color: "var(--brand-ungu)" },
  { key: "restrictedZone", label: "Masuk zona terlarang", color: "var(--brand-lavender)" },
  { key: "overLimit", label: "Lewat batas aman", color: "var(--brand-teal)" },
] as const;

export type ViolationKey = (typeof VIOLATION_SERIES)[number]["key"];

// Urutan segmen donut zona: ungu, lavender, teal, navy, mint
export const ZONE_COLORS = [
  "var(--brand-ungu)",
  "var(--brand-lavender)",
  "var(--brand-teal)",
  "var(--brand-navy)",
  "var(--brand-mint)",
] as const;
