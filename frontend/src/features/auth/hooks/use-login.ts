"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";

import { login } from "@/features/auth/services/auth-service";
import { resetRefreshState } from "@/features/auth/refresh";
import { saveSession } from "@/features/auth/session";
import { resetSessionEndState } from "@/features/auth/session-end";

/**
 * Login admin (endpoint A1).
 *
 * Setelah sukses: sesi disimpan (token + data user), lalu diarahkan ke
 * Dashboard. `replace` dipakai supaya tombol Back tidak kembali ke form login.
 * Tidak perlu `router.refresh()`: navigasi ini sudah memuat ulang server
 * component tujuan beserta cookie sesi yang baru dipasang.
 */
export function useLogin() {
  const router = useRouter();

  return useMutation({
    mutationFn: login,
    // Percobaan login yang gagal tidak diulang otomatis; pengguna yang memutuskan.
    retry: false,
    onSuccess: (session) => {
      // Siapkan lagi penjaga sesi: tab yang sama bisa login ulang setelah
      // kedaluwarsa, dan `ended` harus kembali false agar logout otomatis
      // berikutnya tetap jalan.
      resetSessionEndState();
      resetRefreshState();
      saveSession(session);
      router.replace("/dashboard");
    },
  });
}
