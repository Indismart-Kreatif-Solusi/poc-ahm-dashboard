import type { MutationMockResolver } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";

/**
 * Simulator endpoint A3 `POST /auth/logout` untuk mode mock.
 *
 * Backend menerima `refresh_token` untuk mencabut sesi di sisi server. Mock ini
 * meniru validasi itu: tanpa `refresh_token` dianggap permintaan tidak lengkap,
 * sama seperti backend asli. Modul ini bisa dihapus begitu endpoint A3 tersedia.
 */
export const mockLogout: MutationMockResolver<null> = (body) => {
  const refreshToken = (body as { refresh_token?: string } | undefined)?.refresh_token;

  if (!refreshToken) {
    throw new ApiError("refresh_token wajib dikirim.", {
      code: "VALIDATION_ERROR",
      status: 400,
    });
  }

  return { success: true, data: null };
};
