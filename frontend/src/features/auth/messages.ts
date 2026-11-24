import { ApiError } from "@/lib/api/errors";
import type { ApiErrorCode } from "@/lib/api/types";

/**
 * Pesan error login yang ditampilkan di form.
 *
 * Kode dari kontrak dipetakan ke kalimat yang aman dibaca pengguna, supaya
 * teks dari backend (yang bisa berubah) tidak langsung muncul di layar.
 * 401 INVALID_CREDENTIALS dan 423 ACCOUNT_LOCKED wajib punya pesan sendiri.
 */
const MESSAGE_BY_CODE: Partial<Record<ApiErrorCode, string>> = {
  INVALID_CREDENTIALS: "Username atau password salah.",
  ACCOUNT_LOCKED: "Akun terkunci karena terlalu banyak percobaan gagal. Hubungi admin sistem.",
  VALIDATION_ERROR: "Periksa kembali username dan password.",
  NETWORK_ERROR: "Tidak dapat terhubung ke server. Periksa koneksi lalu coba lagi.",
  MOCK_MISSING: "Endpoint login belum tersedia.",
};

const FALLBACK_MESSAGE = "Gagal masuk. Coba lagi.";

export function loginErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return MESSAGE_BY_CODE[error.code] ?? error.message ?? FALLBACK_MESSAGE;
  }

  return FALLBACK_MESSAGE;
}
