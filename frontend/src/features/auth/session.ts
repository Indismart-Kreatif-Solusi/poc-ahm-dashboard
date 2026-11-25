import {
  SESSION_COOKIE,
  SESSION_COOKIE_MAX_AGE,
  SESSION_STORAGE_KEY,
} from "@/features/auth/constants";
import type { AuthSession } from "@/features/auth/types";

/**
 * Satu pintu baca/tulis sesi di browser.
 *
 * - **localStorage** menyimpan `access_token`, `refresh_token`, dan data user
 *   (sesuai tugas #37). Hanya bisa dibaca dari client component.
 * - **cookie penanda** dipakai `proxy.ts` untuk menjaga rute `(app)` di sisi
 *   server. Isinya `1`, bukan token, jadi tidak ada kredensial di cookie.
 *
 * Keduanya selalu ditulis dan dihapus bersamaan supaya status login tidak
 * pernah berbeda antara server dan client.
 */

function isBrowser() {
  return typeof window !== "undefined";
}

/** Sesi aktif, atau `null` bila belum login / data rusak. */
export function getSession(): AuthSession | null {
  if (!isBrowser()) return null;

  try {
    const raw = window.localStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;

    const parsed = JSON.parse(raw) as Partial<AuthSession>;
    if (!parsed.accessToken || !parsed.user) return null;

    return parsed as AuthSession;
  } catch {
    // localStorage bisa berisi data lama/rusak; anggap belum login.
    return null;
  }
}

/** Simpan sesi hasil login ke localStorage + pasang cookie penanda. */
export function saveSession(session: AuthSession) {
  if (!isBrowser()) return;

  window.localStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));

  const secure = window.location.protocol === "https:" ? "; secure" : "";
  document.cookie = `${SESSION_COOKIE}=1; path=/; max-age=${SESSION_COOKIE_MAX_AGE}; samesite=lax${secure}`;
}

/** Hapus sesi dari localStorage dan cookie penanda. */
export function clearSession() {
  if (!isBrowser()) return;

  window.localStorage.removeItem(SESSION_STORAGE_KEY);
  document.cookie = `${SESSION_COOKIE}=; path=/; max-age=0; samesite=lax`;
}

/** True bila ada sesi tersimpan di browser ini. */
export function hasSession() {
  return getSession() !== null;
}
