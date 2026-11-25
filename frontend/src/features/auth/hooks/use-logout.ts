"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";

import { logout } from "@/features/auth/services/auth-service";
import { clearSession, getSession } from "@/features/auth/session";

/**
 * A3 — logout.
 *
 * `onSettled` dipakai, bukan `onSuccess`: kalau backend gagal menjawab (server
 * mati / jaringan putus), pengguna tetap harus bisa keluar. Yang wajib berhasil
 * adalah pembersihan di sisi browser, bukan panggilan API-nya.
 *
 * `queryClient.clear()` membuang cache data dashboard supaya tidak terbawa ke
 * sesi pengguna berikutnya di tab yang sama.
 */
export function useLogout() {
  const router = useRouter();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => logout(getSession()?.refreshToken),
    retry: false,
    onSettled: () => {
      clearSession();
      queryClient.clear();
      router.replace("/login");
    },
  });
}
