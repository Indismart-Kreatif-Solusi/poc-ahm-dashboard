import type { ApiEnvelope } from "./types";

/**
 * JSON mock diimpor TypeScript sebagai tipe luas (`success: boolean`), padahal
 * kontrak menuntut `success: true`. Fungsi ini memusatkan cast tersebut supaya
 * service tetap membaca bentuk envelope yang sama dengan response backend.
 */
export function asMock<T, M = unknown>(payload: unknown): ApiEnvelope<T, M> {
  return payload as ApiEnvelope<T, M>;
}
