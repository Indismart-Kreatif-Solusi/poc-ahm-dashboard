/* ------------------------------------------------------------------ */
/* DTO — bentuk sesuai kontrak                                         */
/* ------------------------------------------------------------------ */

/** `GET /auth/me` — pengguna yang sedang login (dipakai sidebar & sesi). */
export type AuthMe = {
  id: number;
  username: string;
  full_name: string;
  initials: string;
  avatar_url: string | null;
  role: string;
  role_label: string;
  position: string;
  shift: string;
  last_login_at: string;
};

/** Body `POST /auth/login` (endpoint A1). */
export type LoginRequest = {
  username: string;
  password: string;
};

/** Response `POST /auth/login` (endpoint A1). */
export type LoginDto = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: AuthMe;
};

/** Body `POST /auth/refresh` (rotasi refresh token). */
export type RefreshRequest = {
  refresh_token: string;
};

/**
 * Response `POST /auth/refresh`.
 *
 * Sama dengan `LoginDto` tanpa `user`: rotasi token tidak mengubah profil,
 * jadi `user` di sesi yang tersimpan dipakai ulang.
 */
export type TokenPairDto = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
};

/* ------------------------------------------------------------------ */
/* View model — dipakai komponen & penyimpanan sesi                     */
/* ------------------------------------------------------------------ */

/**
 * Sesi yang disimpan di browser setelah login berhasil.
 * `expiresAt` dihitung dari `expires_in` supaya UI bisa tahu kapan token habis
 * tanpa perlu membongkar isi JWT.
 */
export type AuthSession = {
  accessToken: string;
  refreshToken: string;
  user: AuthMe;
  expiresAt: number;
};
