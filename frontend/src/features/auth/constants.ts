/**
 * Nama cookie penanda sesi.
 *
 * Cookie ini sengaja hanya berisi penanda (bukan token) supaya `proxy.ts`
 * bisa menjaga rute `(app)` di sisi server tanpa membawa kredensial ke setiap
 * request. Token asli disimpan di localStorage (lihat `session.ts`).
 */
export const SESSION_COOKIE = "ahm_session";

/** Key localStorage untuk access_token, refresh_token, dan data user. */
export const SESSION_STORAGE_KEY = "ahm.session";

/** Umur cookie penanda (detik) — satu shift kerja. */
export const SESSION_COOKIE_MAX_AGE = 60 * 60 * 8;
