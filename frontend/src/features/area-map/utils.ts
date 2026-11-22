export type RiskLevel = "danger" | "warning" | "normal";

// Batas persen okupansi, perlu dikonfirmasi tim
export const RISK_THRESHOLDS = { danger: 90, warning: 75 } as const;

export function getRiskLevel(percent: number): RiskLevel {
  if (percent >= RISK_THRESHOLDS.danger) return "danger";
  if (percent >= RISK_THRESHOLDS.warning) return "warning";
  return "normal";
}

// Zona aman memakai ungu brand, bukan hijau (sesuai Figma dan Color Guide)
export const RISK_COLOR: Record<RiskLevel, string> = {
  danger: "var(--status-danger)",
  warning: "var(--status-warning)",
  normal: "var(--brand-ungu)",
};

// Warna teks persen di daftar zona
export const RISK_PERCENT_CLASS: Record<RiskLevel, string> = {
  danger: "text-status-danger",
  warning: "text-status-warning",
  normal: "text-muted-foreground",
};