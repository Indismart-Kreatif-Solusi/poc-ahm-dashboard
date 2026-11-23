import type { ApiEnvelope, ApiErrorCode, ApiErrorDetail, ApiResult } from "./types";

/**
 * Satu tipe error untuk seluruh aplikasi.
 * `code` mengikuti kontrak backend supaya UI bisa membedakan penyebabnya
 * (mis. TOKEN_EXPIRED vs VALIDATION_ERROR) tanpa membaca teks pesan.
 */
export class ApiError extends Error {
  code: ApiErrorCode;
  status?: number;
  details?: ApiErrorDetail[];

  constructor(
    message: string,
    options: { code?: ApiErrorCode; status?: number; details?: ApiErrorDetail[] } = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.code = options.code ?? "INTERNAL_ERROR";
    this.status = options.status;
    this.details = options.details;
  }
}

/** True jika payload berbentuk { success: true, data }. */
export function isApiEnvelope<T = unknown, M = unknown>(
  payload: unknown,
): payload is ApiEnvelope<T, M> {
  return (
    typeof payload === "object" &&
    payload !== null &&
    "success" in payload &&
    (payload as { success?: unknown }).success === true &&
    "data" in payload
  );
}

/** True jika payload berbentuk { success: false, error }. */
export function isApiErrorEnvelope(
  payload: unknown,
): payload is { success: false; error: { code?: ApiErrorCode; message?: string; details?: ApiErrorDetail[] } } {
  return (
    typeof payload === "object" &&
    payload !== null &&
    "success" in payload &&
    (payload as { success?: unknown }).success === false &&
    "error" in payload
  );
}

/**
 * Buka envelope menjadi { data, meta }.
 * Data mentah (mock lama / response tanpa envelope) tetap diterima supaya
 * migrasi bertahap tidak memutus halaman yang belum diperbarui.
 */
export function unwrapResponse<T, M = unknown>(
  payload: ApiEnvelope<T, M> | T,
): ApiResult<T, M> {
  if (isApiEnvelope<T, M>(payload)) {
    return { data: payload.data, meta: payload.meta };
  }

  return { data: payload as T };
}

/** Ubah payload error apa pun menjadi ApiError. */
export function toApiError(payload: unknown, fallbackMessage: string): ApiError {
  if (isApiErrorEnvelope(payload)) {
    return new ApiError(payload.error?.message ?? fallbackMessage, {
      code: payload.error?.code,
      details: payload.error?.details,
    });
  }

  return new ApiError(fallbackMessage);
}
