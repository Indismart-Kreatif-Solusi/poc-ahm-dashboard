import type { MapPoint, RiskThresholds } from "@/features/area-map/types";

export type RiskLevel = "danger" | "warning" | "normal";

// Ambang bawaan bila API tidak mengirim `thresholds`. Nilainya sama dengan task #40
// dan kontrak: aman < 85%, waspada 85–89%, kritis >= 90%.
export const RISK_THRESHOLDS: RiskThresholds = { warning: 85, danger: 90 };

export function getRiskLevel(
  percent: number,
  thresholds: RiskThresholds = RISK_THRESHOLDS,
): RiskLevel {
  if (percent >= thresholds.danger) return "danger";
  if (percent >= thresholds.warning) return "warning";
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

/**
 * Titik tengah polygon dalam persen (0-100).
 * Dipakai untuk menaruh badge nomor zona tepat di tengah bentuknya.
 */
export function centroidPercent(points: MapPoint[]) {
  const total = points.reduce((sum, [x, y]) => [sum[0] + x, sum[1] + y], [0, 0]);

  return {
    x: (total[0] / points.length) * 100,
    y: (total[1] / points.length) * 100,
  };
}

/**
 * Bila polygon berupa empat titik yang sejajar sumbu (persegi panjang), kembalikan
 * bentuk kotaknya. Komponen denah memakai ini untuk menggambar `<rect>` bersudut
 * membulat seperti Figma; bentuk lain tetap digambar sebagai `<polygon>`.
 */
export function asRectangle(points: MapPoint[]) {
  if (points.length !== 4) return null;

  const xs = [...new Set(points.map(([x]) => x))];
  const ys = [...new Set(points.map(([, y]) => y))];

  if (xs.length !== 2 || ys.length !== 2) return null;

  const [minX, maxX] = [Math.min(...xs), Math.max(...xs)];
  const [minY, maxY] = [Math.min(...ys), Math.max(...ys)];

  return { x: minX, y: minY, width: maxX - minX, height: maxY - minY };
}

/**
 * Kotak pembatas polygon dalam persen (0-100).
 * Dipakai untuk menaruh label nama zona di sudut kiri atas bentuknya, seperti Figma,
 * dan untuk menghitung titik tengah bentuk yang bukan persegi panjang.
 */
export function boundingBoxPercent(points: MapPoint[]) {
  const xs = points.map(([x]) => x);
  const ys = points.map(([, y]) => y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);

  return {
    left: minX * 100,
    top: minY * 100,
    width: (maxX - minX) * 100,
    height: (maxY - minY) * 100,
  };
}
