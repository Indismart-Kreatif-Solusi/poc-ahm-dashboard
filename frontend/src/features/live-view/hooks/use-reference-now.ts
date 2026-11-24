"use client";

import { useEffect, useState } from "react";

import { referenceNow } from "@/features/live-view/utils";

/**
 * Waktu acuan (lihat `referenceNow`) yang diperbarui tiap `intervalMs`.
 * Bernilai `null` sampai komponen ter-mount, supaya aman dari hydration mismatch.
 */
export function useReferenceNow(intervalMs = 15_000): Date | null {
  const [now, setNow] = useState<Date | null>(null);

  useEffect(() => {
    const tick = () => setNow(referenceNow());
    const first = window.setTimeout(tick, 0);
    const id = window.setInterval(tick, intervalMs);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(id);
    };
  }, [intervalMs]);

  return now;
}
