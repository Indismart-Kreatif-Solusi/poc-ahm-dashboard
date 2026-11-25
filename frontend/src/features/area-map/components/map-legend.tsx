import type { RiskThresholds } from "@/features/area-map/types";
import { RISK_COLOR } from "@/features/area-map/utils";

/**
 * Legend status zona di header kartu denah (Figma).
 * Labelnya dihitung dari `thresholds` response M1, jadi kalau backend mengubah
 * ambang, teks legend ikut berubah tanpa menyentuh kode.
 */
export function MapLegend({ thresholds }: { thresholds: RiskThresholds }) {
  const items = [
    { key: "safe", color: RISK_COLOR.normal, label: `Aman < ${thresholds.warning}%` },
    {
      key: "warning",
      color: RISK_COLOR.warning,
      label: `Waspada ${thresholds.warning}–${thresholds.danger - 1}%`,
    },
    { key: "danger", color: RISK_COLOR.danger, label: `Kritis ≥ ${thresholds.danger}%` },
  ];

  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {items.map((item) => (
        <li key={item.key} className="flex items-center gap-1.5 whitespace-nowrap">
          <span
            aria-hidden
            className="size-2.5 shrink-0 rounded-[3px]"
            style={{ background: item.color }}
          />
          {item.label}
        </li>
      ))}
    </ul>
  );
}
