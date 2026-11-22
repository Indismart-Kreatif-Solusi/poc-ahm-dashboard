// Satu-satunya tempat warna chart, mengikuti Color Guide AHM
export const VIOLATION_SERIES = [
  {
    key: "restrictedZone",
    label: "Masuk zona terlarang",
    shortLabel: "Zona terlarang",
    color: "var(--brand-lavender)",
  },
  {
    key: "overLimit",
    label: "Lewat batas aman",
    shortLabel: "Lewat batas aman",
    color: "var(--brand-teal)",
  },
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


export const PREDICTION_SERIES = {
  actual: { label: "Aktual", color: "var(--brand-ungu)" },
  predicted: { label: "Prediksi model", color: "var(--brand-teal)" },
} as const;