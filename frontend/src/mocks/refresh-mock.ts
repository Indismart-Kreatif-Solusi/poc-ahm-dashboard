import type { TokenPairDto } from "@/features/auth/types";
import type { MutationMockResolver } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";

/**
 * Simulator rotasi refresh token (`POST /auth/refresh`) untuk mode mock.
 *
 * Backend mewajibkan `refresh_token` dan menolaknya bila tidak dikenal
 * (401 `UNAUTHORIZED`). Mock meniru kedua hal itu supaya jalur error di
 * service dan komponen sama seperti saat API asli dipakai.
 */
export const mockRefresh: MutationMockResolver<TokenPairDto> = (body) => {
  const refreshToken = (body as { refresh_token?: string } | undefined)?.refresh_token;

  if (!refreshToken) {
    throw new ApiError("refresh_token wajib dikirim.", {
      code: "VALIDATION_ERROR",
      status: 400,
    });
  }

  return {
    success: true,
    data: {
      // Token palsu tapi unik per rotasi, supaya sesi bisa dibedakan saat tes.
      access_token: `mock.access.${Date.now().toString(36)}`,
      refresh_token: `mock.refresh.${Date.now().toString(36)}`,
      token_type: "Bearer",
      expires_in: 3600,
    },
  };
};
