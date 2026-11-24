"use client";

import { useQuery } from "@tanstack/react-query";

import { getMe } from "@/features/auth/services/auth-service";
import { queryKeys } from "@/lib/api";

/**
 * A4 — `GET /auth/me`.
 *
 * Dipakai halaman Pengaturan untuk menampilkan identitas pengguna. Query key
 * `authMe` sengaja dipakai bersama supaya nanti bisa diinvalidasi dari satu tempat
 * (mis. setelah profil berubah).
 */
export function useAuthMe() {
  return useQuery({
    queryKey: queryKeys.authMe(),
    queryFn: getMe,
  });
}
