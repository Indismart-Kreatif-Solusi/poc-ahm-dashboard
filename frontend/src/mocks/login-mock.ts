import type { LoginDto, LoginRequest } from "@/features/auth/types";
import { ApiError } from "@/lib/api/errors";
import type { MockResolver } from "@/lib/api/client";

import loginFile from "@/mocks/login.json";

/**
 * Simulator endpoint A1 `POST /auth/login` untuk mode mock.
 *
 * Backend belum ada, tetapi alur login harus bisa diperiksa ujung ke ujung:
 * validasi kredensial, 401 INVALID_CREDENTIALS, dan 423 ACCOUNT_LOCKED.
 * Karena itu mock ini melempar `ApiError` dengan kode yang sama seperti
 * kontrak, bukan mengembalikan envelope gagal — dengan begitu jalur error di
 * service dan komponen persis sama seperti saat API asli dipakai.
 *
 * Modul ini hanya dipakai saat `USE_MOCK=true` dan bisa dihapus begitu
 * backend menyediakan endpoint A1.
 */

/** Kredensial demo. Ganti/hapus bersama file ini setelah backend siap. */
export const MOCK_CREDENTIALS = {
  username: "rizky.ananda",
  password: "admin123",
  /** Akun contoh yang selalu terkunci, untuk menguji pesan 423. */
  lockedUsername: "locked.admin",
} as const;

const loginPayload = loginFile as unknown as { data: LoginDto };

function readBody(body: unknown): LoginRequest {
  const raw = (body ?? {}) as Partial<LoginRequest>;

  return {
    username: String(raw.username ?? "").trim(),
    password: String(raw.password ?? ""),
  };
}

export const mockLogin: MockResolver<LoginDto> = (_params, body) => {
  const { username, password } = readBody(body);

  // Akun terkunci diperiksa lebih dulu: backend juga menolak sebelum
  // membandingkan password.
  if (username.toLowerCase() === MOCK_CREDENTIALS.lockedUsername) {
    throw new ApiError("Akun terkunci setelah beberapa percobaan gagal.", {
      code: "ACCOUNT_LOCKED",
      status: 423,
    });
  }

  const valid =
    username.toLowerCase() === MOCK_CREDENTIALS.username && password === MOCK_CREDENTIALS.password;

  if (!valid) {
    throw new ApiError("Username atau password salah.", {
      code: "INVALID_CREDENTIALS",
      status: 401,
    });
  }

  return {
    success: true,
    data: loginPayload.data,
  };
};
