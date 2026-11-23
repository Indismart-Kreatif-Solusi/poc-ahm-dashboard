"use client";

import { CalendarDays } from "lucide-react";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { Period } from "@/lib/api";

/**
 * Pilihan periode pada header kartu (kontrak bagian 1).
 * `live` tidak dipakai di dropdown: kartu real-time selalu menampilkan data
 * terbaru tanpa periode.
 */
export const PERIOD_OPTIONS: { value: Period; label: string }[] = [
  { value: "today", label: "Hari ini" },
  { value: "last_7_days", label: "7 hari terakhir" },
  { value: "this_month", label: "Bulan ini" },
  { value: "last_month", label: "Bulan lalu" },
];

type PeriodSelectProps = {
  value: Period;
  onChange: (period: Period) => void;
  /** Nama kontrol untuk pembaca layar, mis. "Pilih periode pelanggaran". */
  label: string;
};

export function PeriodSelect({ value, onChange, label }: PeriodSelectProps) {
  return (
    <Select value={value} onValueChange={(next) => onChange(next as Period)}>
      <SelectTrigger size="sm" aria-label={label} className="text-xs data-[size=sm]:h-7">
        <CalendarDays className="size-3.5 text-muted-foreground" />
        <SelectValue />
      </SelectTrigger>
      <SelectContent position="popper" align="end">
        {PERIOD_OPTIONS.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
