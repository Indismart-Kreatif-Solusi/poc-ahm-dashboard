"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { refreshSessionOnce } from "@/features/auth/refresh";
import { getSession } from "@/features/auth/session";
import {
  consumePendingSessionEnd,
  endSession,
  subscribeSessionEnd,
} from "@/features/auth/session-end";

/** Batas `setTimeout` di browser (2^31-1 ms). Token lebih pendek, ini hanya jaring aman. */
const MAX_TIMEOUT_MS = 2_147_483_647;

/**
 * Penjaga sesi: memperpanjang sesi atau logout otomatis saat access token
 * kedaluwarsa.
 *
 * Dua jalur, karena keduanya bisa terjadi lebih dulu:
 * 1. **Timer** — menghitung sisa umur token dari `expiresAt`. Ini yang menangkap
 *    kasus pengguna diam di satu halaman tanpa request baru. Saat waktu habis,
 *    sesi **diperpanjang** lewat refresh token; logout hanya bila rotasi gagal.
 * 2. **401 dari backend** — ditangkap interceptor `apiClient` (refresh lalu
 *    ulangi request), lalu diteruskan ke sini lewat `subscribeSessionEnd` bila
 *    rotasi gagal. Ini yang menangkap kasus sesi dicabut di server.
 *
 * Setelah sesi berakhir: cache React Query dibersihkan (supaya data pengguna
 * sebelumnya tidak terbawa) lalu diarahkan ke `/login?reason=expired`.
 */
export function SessionGuard() {
  const router = useRouter();
  const queryClient = useQueryClient();

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    let renewing = false;

    const logout = () => {
      queryClient.clear();
      router.replace("/login?reason=expired");
    };

    // 401 yang sudah terjadi sebelum komponen ini mount.
    if (consumePendingSessionEnd()) logout();

    const unsubscribe = subscribeSessionEnd(logout);

    const schedule = () => {
      if (timer) clearTimeout(timer);

      // Rotasi sedang berjalan: jangan panggil `renew()` lagi. Tanpa penjaga
      // ini, `visibilitychange`/`focus` yang datang saat token sudah lewat
      // akan memicu rotasi kedua tepat setelah yang pertama selesai — dan
      // backend merotasi refresh token, jadi yang kedua mestinya ditolak.
      if (renewing) return;

      const session = getSession();
      if (!session) return;

      const remaining = session.expiresAt - Date.now();

      if (remaining <= 0) {
        void renew();
        return;
      }

      // Timer di tab background bisa ditunda browser, jadi saat tab kembali
      // aktif umur token diperiksa ulang (lihat listener di bawah).
      timer = setTimeout(() => void renew(), Math.min(remaining, MAX_TIMEOUT_MS));
    };

    /**
     * Token habis: coba rotasi refresh token, baru logout bila ditolak.
     * Setelah berhasil, timer dipasang ulang untuk umur token yang baru.
     */
    const renew = async () => {
      if (renewing) return;
      renewing = true;

      try {
        await refreshSessionOnce();
        renewing = false;
        schedule();
      } catch {
        renewing = false;
        endSession("expired");
      }
    };

    schedule();

    const recheck = () => {
      if (document.visibilityState === "visible") schedule();
    };

    document.addEventListener("visibilitychange", recheck);
    window.addEventListener("focus", recheck);

    return () => {
      if (timer) clearTimeout(timer);
      unsubscribe();
      document.removeEventListener("visibilitychange", recheck);
      window.removeEventListener("focus", recheck);
    };
  }, [queryClient, router]);

  return null;
}
