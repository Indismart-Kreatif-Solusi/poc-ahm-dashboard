"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { getSession } from "@/features/auth/session";
import {
  consumePendingSessionEnd,
  endSession,
  subscribeSessionEnd,
} from "@/features/auth/session-end";

/** Batas `setTimeout` di browser (2^31-1 ms). Token lebih pendek, ini hanya jaring aman. */
const MAX_TIMEOUT_MS = 2_147_483_647;

/**
 * Penjaga sesi: logout otomatis begitu access token kedaluwarsa.
 *
 * Dua jalur, karena keduanya bisa terjadi lebih dulu:
 * 1. **Timer** — menghitung sisa umur token dari `expiresAt`. Ini yang menangkap
 *    kasus pengguna diam di satu halaman tanpa request baru.
 * 2. **401 dari backend** — ditangkap interceptor `apiClient` lalu diteruskan ke
 *    sini lewat `subscribeSessionEnd`. Ini yang menangkap kasus token dicabut
 *    di server walau `expiresAt` masih jauh.
 *
 * Setelah sesi berakhir: cache React Query dibersihkan (supaya data pengguna
 * sebelumnya tidak terbawa) lalu diarahkan ke `/login?reason=expired`.
 */
export function SessionGuard() {
  const router = useRouter();
  const queryClient = useQueryClient();

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;

    const logout = () => {
      queryClient.clear();
      router.replace("/login?reason=expired");
    };

    // 401 yang sudah terjadi sebelum komponen ini mount.
    if (consumePendingSessionEnd()) logout();

    const unsubscribe = subscribeSessionEnd(logout);

    const schedule = () => {
      if (timer) clearTimeout(timer);

      const session = getSession();
      if (!session) return;

      const remaining = session.expiresAt - Date.now();

      if (remaining <= 0) {
        endSession("expired");
        return;
      }

      // Timer di tab background bisa ditunda browser, jadi saat tab kembali
      // aktif umur token diperiksa ulang (lihat listener di bawah).
      timer = setTimeout(() => endSession("expired"), Math.min(remaining, MAX_TIMEOUT_MS));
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
