import { clearSession } from "@/features/auth/session";

/**
 * Alasan sesi diakhiri otomatis.
 * - `expired`: access token lewat masa berlaku (`expiresAt` sudah terlampaui)
 *   atau backend menjawab 401.
 */
export type SessionEndReason = "expired";

type Listener = (reason: SessionEndReason) => void;

const listeners = new Set<Listener>();

// Beberapa request bisa kena 401 bersamaan (halaman punya banyak card).
// Flag ini memastikan pembersihan dan redirect hanya terjadi sekali.
let ended = false;

// Disimpan supaya 401 yang terjadi sebelum `SessionGuard` ter-mount (mis. saat
// halaman pertama kali dibuka) tetap ditangani, bukan hilang bersama event.
let pending: SessionEndReason | null = null;

/**
 * Akhiri sesi lokal: hapus token + cookie penanda, lalu beri tahu listener.
 *
 * Dipanggil dari luar React (interceptor axios) maupun dari timer di
 * `SessionGuard`. Idempoten — panggilan kedua dan seterusnya diabaikan.
 */
export function endSession(reason: SessionEndReason = "expired") {
  if (typeof window === "undefined" || ended) return;

  ended = true;
  pending = reason;
  clearSession();

  for (const listener of listeners) listener(reason);
}

/** Daftar listener redirect. Mengembalikan fungsi untuk berhenti mendengarkan. */
export function subscribeSessionEnd(listener: Listener) {
  listeners.add(listener);

  return () => {
    listeners.delete(listener);
  };
}

/**
 * Ambil alasan yang belum sempat ditangani listener, lalu kosongkan.
 * Dipakai `SessionGuard` saat mount untuk mengejar 401 yang datang lebih dulu.
 */
export function consumePendingSessionEnd(): SessionEndReason | null {
  const reason = pending;
  pending = null;

  return reason;
}

/**
 * Siapkan lagi modul ini untuk sesi berikutnya (dipanggil setelah login).
 * Tanpa ini, kedaluwarsa kedua di tab yang sama tidak akan memicu logout.
 */
export function resetSessionEndState() {
  ended = false;
  pending = null;
}
