"use client";

import { Radio } from "lucide-react";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";

export type LiveMode = "live" | "paused";

const OPTIONS: { value: LiveMode; label: string }[] = [
  { value: "live", label: "Live" },
  { value: "paused", label: "Jeda" },
];

type LiveSelectProps = {
  value: LiveMode;
  onChange: (mode: LiveMode) => void;
  /** Nama kontrol untuk pembaca layar. */
  label?: string;
};

/**
 * Kontrol "Live" pada header kartu (Figma): pill berbingkai dengan ikon,
 * teks status, dan panah. Mengganti polling otomatis, bukan sekadar hiasan.
 */
export function LiveSelect({ value, onChange, label = "Mode pembaruan data" }: LiveSelectProps) {
  const live = value === "live";

  return (
    <Select value={value} onValueChange={(next) => onChange(next as LiveMode)}>
      <SelectTrigger size="sm" aria-label={label} className="gap-1 text-xs data-[size=sm]:h-7">
        <Radio
          className={cn("size-3.5", live ? "text-status-safe" : "text-muted-foreground")}
          aria-hidden
        />
        <SelectValue />
      </SelectTrigger>
      <SelectContent position="popper" align="end">
        {OPTIONS.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
