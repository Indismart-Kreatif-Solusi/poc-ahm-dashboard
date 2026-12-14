import type { Method } from "axios";

import { apiClient } from "@/lib/api-client";
import { MOCK_DELAY_MS, shouldUseRealApi } from "@/lib/constants";

import { ApiError, unwrapResponse } from "./errors";
import { buildQueryParams, type QueryInput } from "./params";
import type { ApiEnvelope, ApiResult } from "./types";

/**
 * Mock yang perlu meniru perilaku backend (mis. filter & pagination) bisa
 * berupa fungsi. Parameter yang sama dengan request asli diteruskan, sehingga
 * komponen tidak tahu apakah datanya dihitung lokal atau diambil dari server.
 *
 * `body` hanya terisi untuk request POST (mis. login), dan boleh diabaikan
 * oleh mock yang hanya membaca query parameter.
 */
export type MockResolver<T, M = unknown> = (
  params?: QueryInput,
  body?: unknown,
) => ApiEnvelope<T, M> | T | Promise<ApiEnvelope<T, M> | T>;

export type RequestOptions<T, M = unknown> = {
  /** Parameter query; otomatis diubah ke snake_case dan dibuang bila kosong. */
  params?: QueryInput;
  /** Metode HTTP. Default `GET`. */
  method?: "GET" | "POST";
  /** Body JSON untuk `POST`. Ikut diteruskan ke mock sebagai argumen kedua. */
  body?: unknown;
  /** Data mock berbentuk envelope kontrak, atau fungsi yang meniru endpoint. */
  mock?: ApiEnvelope<T, M> | T | MockResolver<T, M>;
};

/**
 * Satu pintu keluar untuk semua request data.
 *
 * - `shouldUseRealApi(path) === false` -> pakai `options.mock`, tanpa jaringan.
 * - `shouldUseRealApi(path) === true`  -> panggil backend sungguhan, lalu buka envelope.
 *
 * Dengan begitu service tidak pernah tahu apakah datanya dari mock atau API,
 * dan saat backend siap cukup ganti env tanpa mengubah komponen.
 */
export async function request<T, M = unknown>(
  path: string,
  options: RequestOptions<T, M> = {},
): Promise<ApiResult<T, M>> {
  if (!shouldUseRealApi(path)) {
    await new Promise((resolve) => setTimeout(resolve, MOCK_DELAY_MS));

    const mock = options.mock;

    if (mock === undefined) {
      throw new ApiError(`Mock untuk ${path} belum tersedia.`, { code: "MOCK_MISSING" });
    }

    const payload =
      typeof mock === "function"
        ? await (mock as MockResolver<T, M>)(options.params, options.body)
        : (mock as ApiEnvelope<T, M> | T);

    return unwrapResponse<T, M>(payload);
  }

  const response =
    options.method === "POST"
      ? await apiClient.post<ApiEnvelope<T, M> | T>(path, options.body, {
          params: buildQueryParams(options.params),
        })
      : await apiClient.get<ApiEnvelope<T, M> | T>(path, {
          params: buildQueryParams(options.params),
        });

  return unwrapResponse<T, M>(response.data);
}

/** Mock untuk request yang mengubah data; menerima body yang sama dengan request asli. */
export type MutationMockResolver<T, M = unknown> = (
  body?: unknown,
) => ApiEnvelope<T, M> | T | Promise<ApiEnvelope<T, M> | T>;

export type SendOptions<T, M = unknown> = {
  /** Body JSON request (mis. form kamera / zona). */
  body?: unknown;
  /** Data mock, atau fungsi yang meniru endpoint (termasuk melempar ApiError validasi). */
  mock?: ApiEnvelope<T, M> | T | MutationMockResolver<T, M>;
};

/**
 * Pasangan `request()` untuk POST / PUT / DELETE (mis. C2/C3 kamera, Z2/Z3 zona).
 * Aturan mock sama: endpoint yang belum terintegrasi memakai `options.mock`,
 * selain itu memanggil backend. Error validasi backend tetap sampai ke UI
 * sebagai ApiError (lewat interceptor apiClient).
 */
export async function send<T, M = unknown>(
  method: Extract<Method, "POST" | "PUT" | "PATCH" | "DELETE">,
  path: string,
  options: SendOptions<T, M> = {},
): Promise<ApiResult<T, M>> {
  if (!shouldUseRealApi(path)) {
    await new Promise((resolve) => setTimeout(resolve, MOCK_DELAY_MS));

    const mock = options.mock;

    if (mock === undefined) {
      throw new ApiError(`Mock untuk ${method} ${path} belum tersedia.`, { code: "MOCK_MISSING" });
    }

    const payload =
      typeof mock === "function"
        ? await (mock as MutationMockResolver<T, M>)(options.body)
        : (mock as ApiEnvelope<T, M> | T);

    return unwrapResponse<T, M>(payload);
  }

  const response = await apiClient.request<ApiEnvelope<T, M> | T>({
    method,
    url: path,
    data: options.body,
  });

  // 204 No Content (mis. DELETE) tidak punya body
  if (response.status === 204) return { data: undefined as T };

  return unwrapResponse<T, M>(response.data);
}
