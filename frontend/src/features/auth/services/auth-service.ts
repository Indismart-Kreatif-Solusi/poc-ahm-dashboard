import type { AuthMe, AuthSession, LoginDto, LoginRequest } from "@/features/auth/types";
import { request, send } from "@/lib/api/client";
import { asMock } from "@/lib/api/mock";
import mockAuthMe from "@/mocks/auth-me.json";
import { mockLogin } from "@/mocks/login-mock";
import { mockLogout } from "@/mocks/logout-mock";

const LOGIN_ENDPOINT = "/auth/login";
const ME_ENDPOINT = "/auth/me";
const LOGOUT_ENDPOINT = "/auth/logout";

/**
 * A1 — `POST /auth/login`.
 *
 * DTO (`snake_case`) dipetakan ke `AuthSession` (`camelCase`) di sini, jadi
 * komponen tidak pernah menyentuh bentuk mentah response dan penyesuaian
 * kontrak cukup dilakukan di satu tempat.
 */
export async function login(credentials: LoginRequest): Promise<AuthSession> {
  const { data } = await request<LoginDto>(LOGIN_ENDPOINT, {
    method: "POST",
    body: credentials,
    mock: mockLogin,
  });

  return {
    accessToken: data.access_token,
    refreshToken: data.refresh_token,
    user: data.user,
    // `expires_in` dalam detik; disimpan sebagai epoch ms supaya mudah dibandingkan.
    expiresAt: Date.now() + data.expires_in * 1000,
  };
}

/** A4 — `GET /auth/me`: data pengguna yang sedang masuk (halaman Pengaturan). */
export async function getMe(): Promise<AuthMe> {
  const { data } = await request<AuthMe>(ME_ENDPOINT, {
    mock: asMock<AuthMe>(mockAuthMe),
  });

  return data;
}

/**
 * A3 — `POST /auth/logout`: cabut sesi di sisi server.
 *
 * Pemanggil tetap harus menghapus sesi lokal walau request ini gagal, karena
 * pengguna tidak boleh tertahan login hanya karena backend tidak menjawab.
 */
export async function logout(refreshToken?: string): Promise<void> {
  await send<null>("POST", LOGOUT_ENDPOINT, {
    body: { refresh_token: refreshToken },
    mock: mockLogout,
  });
}
