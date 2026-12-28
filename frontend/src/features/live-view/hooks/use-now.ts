"use client";

import { useEffect, useState } from "react";

/**
 * Jam browser (WIB) yang mengikuti waktu sebenarnya.
 *
 * Bernilai `null` sampai komponen ter-mount, supaya aman dari hydration mismatch.
 * Nilai pertama langsung diisi, lalu pembaruan diselaraskan ke pergantian menit
 * berikutnya agar tampilan `HH:mm` tidak telat.
 */
export function useNow(): Date | null {
  const [now, setNow] = useState<Date | null>(null);

  useEffect(() => {
    const tick = () => setNow(new Date());
    const initial = window.setTimeout(tick, 0);
    const delayToNextMinute = 60_000 - (Date.now() % 60_000);
    let interval: number | undefined;
    const align = window.setTimeout(() => {
      tick();
      interval = window.setInterval(tick, 60_000);
    }, delayToNextMinute);

    return () => {
      window.clearTimeout(initial);
      window.clearTimeout(align);
      if (interval !== undefined) window.clearInterval(interval);
    };
  }, []);

  return now;
}
