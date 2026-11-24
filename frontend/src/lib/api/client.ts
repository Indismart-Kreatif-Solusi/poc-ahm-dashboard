import { apiClient } from "@/lib/api-client";
import { MOCK_DELAY_MS, USE_MOCK } from "@/lib/constants";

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
 * - `USE_MOCK=true`  -> pakai `options.mock`, tanpa menyentuh jaringan.
 * - `USE_MOCK=false` -> panggil backend sungguhan, lalu buka envelope.
 *
 * Dengan begitu service tidak pernah tahu apakah datanya dari mock atau API,
 * dan saat backend siap cukup ganti env tanpa mengubah komponen.
 */
export async function request<T, M = unknown>(
  path: string,
  options: RequestOptions<T, M> = {},
): Promise<ApiResult<T, M>> {
  if (USE_MOCK) {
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
