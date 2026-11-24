import type { AuthSession, LoginDto, LoginRequest } from "@/features/auth/types";
import { request } from "@/lib/api/client";
import { mockLogin } from "@/mocks/login-mock";

const LOGIN_ENDPOINT = "/auth/login";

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
