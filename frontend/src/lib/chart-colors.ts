// Satu-satunya tempat warna chart, mengikuti Color Guide AHM
export const VIOLATION_SERIES = [
  {
    key: "restricted_zone",
    label: "Masuk zona terlarang",
    shortLabel: "Zona terlarang",
    color: "var(--brand-ungu)",
  },
  {
    key: "safety_line",
    label: "Lewat batas aman",
    shortLabel: "Lewat batas aman",
    color: "var(--brand-teal)",
  },
] as const;

export type ViolationKey = (typeof VIOLATION_SERIES)[number]["key"];

// Urutan segmen donut zona menurut peringkat terbesar: ungu, teal, lavender, navy, mint
// (sesuai Figma: zona terpadat selalu ungu).
export const ZONE_COLORS = [
  "var(--brand-ungu)",
  "var(--brand-teal)",
  "var(--brand-lavender)",
  "var(--brand-navy)",
  "var(--brand-mint)",
] as const;


export const PREDICTION_SERIES = {
  actual: { label: "Aktual", color: "var(--brand-ungu)" },
  predicted: { label: "Prediksi model", color: "var(--brand-teal)" },
} as const;