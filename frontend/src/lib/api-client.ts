import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";

import { isRefreshable, refreshSessionOnce } from "@/features/auth/refresh";
import { getSession } from "@/features/auth/session";
import { endSession } from "@/features/auth/session-end";
import { ApiError } from "@/lib/api/errors";
import type { ApiErrorCode, ApiErrorDetail } from "@/lib/api/types";
import { API_URL } from "@/lib/constants";

export { ApiError };

// Bentuk error dari backend: { success: false, error: { code, message, details } }
type ErrorPayload = {
  message?: string;
  error?: { code?: ApiErrorCode; message?: string; details?: ApiErrorDetail[] };
};

const CODE_BY_STATUS: Record<number, ApiErrorCode> = {
  400: "VALIDATION_ERROR",
  401: "UNAUTHORIZED",
  403: "FORBIDDEN",
  404: "NOT_FOUND",
  409: "CONFLICT",
  423: "ACCOUNT_LOCKED",
  500: "INTERNAL_ERROR",
};

export const apiClient = axios.create({
  baseURL: API_URL,
  timeout: 15_000,
  headers: { "Content-Type": "application/json" },
});

// Request: lampirkan access token dari sesi lokal ke setiap panggilan backend.
// Sesi disimpan di localStorage, jadi header hanya terpasang untuk request yang
// berjalan di browser (semua data saat ini diambil lewat React Query di client).
apiClient.interceptors.request.use((config) => {
  const session = getSession();

  if (session?.accessToken) {
    config.headers.set("Authorization", `Bearer ${session.accessToken}`);
  }

  return config;
});

// Endpoint yang 401-nya bukan tanda sesi kedaluwarsa. Login gagal memakai
// `INVALID_CREDENTIALS`, jadi tidak boleh memicu logout otomatis.
const AUTH_EXEMPT_PATHS = ["/auth/login", "/auth/refresh"];

function isAuthExempt(url?: string) {
  return Boolean(url && AUTH_EXEMPT_PATHS.some((path) => url.includes(path)));
}

/**
 * Tandai request yang sedang diulang setelah refresh.
 *
 * Ditaruh di objek `config` (bukan di state modul) supaya status ulang melekat
 * pada request itu saja. Tanpa penanda ini, 401 dari retry akan memicu refresh
 * lagi dan bisa berputar terus.
 */
type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean };

// Response: ubah semua error jadi ApiError dengan kode dari kontrak.
apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ErrorPayload>) => {
    const status = error.response?.status;
    const payload = error.response?.data;
    const config = error.config as RetriableConfig | undefined;

    // 401 di luar login/refresh berarti access token kedaluwarsa. Coba rotasi
    // refresh token dulu, lalu ulangi request aslinya sekali. Bila rotasi
    // ikut ditolak (atau request ini sudah pernah diulang), sesi barulah
    // diakhiri dan `SessionGuard` yang mengarahkan ke /login.
    if (isRefreshable(status) && !isAuthExempt(config?.url)) {
      if (config && !config._retried) {
        config._retried = true;
        try {
          const accessToken = await refreshSessionOnce();
          config.headers.set("Authorization", `Bearer ${accessToken}`);
          return apiClient.request(config);
        } catch {
          // jatuh ke penanganan error di bawah
        }
      }

      endSession("expired");
    }

    if (error.code === "ECONNABORTED") {
      return Promise.reject(new ApiError("Permintaan timeout.", { code: "NETWORK_ERROR", status }));
    }

    if (!error.response) {
      return Promise.reject(
        new ApiError("Tidak dapat terhubung ke server.", { code: "NETWORK_ERROR" }),
      );
    }

    const message =
      payload?.error?.message ?? payload?.message ?? error.message ?? "Terjadi kesalahan.";

    return Promise.reject(
      new ApiError(message, {
        code: payload?.error?.code ?? (status ? CODE_BY_STATUS[status] : undefined),
        status,
        details: payload?.error?.details,
      }),
    );
  },
);
