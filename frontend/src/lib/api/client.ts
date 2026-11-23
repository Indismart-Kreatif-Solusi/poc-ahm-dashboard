import { apiClient } from "@/lib/api-client";
import { MOCK_DELAY_MS, USE_MOCK } from "@/lib/constants";

import { ApiError, unwrapResponse } from "./errors";
import { buildQueryParams, type QueryInput } from "./params";
import type { ApiEnvelope, ApiResult } from "./types";

/**
 * Mock yang perlu meniru perilaku backend (mis. filter & pagination) bisa
 * berupa fungsi. Parameter yang sama dengan request asli diteruskan, sehingga
 * komponen tidak tahu apakah datanya dihitung lokal atau diambil dari server.
 */
export type MockResolver<T, M = unknown> = (
  params?: QueryInput,
) => ApiEnvelope<T, M> | T | Promise<ApiEnvelope<T, M> | T>;

export type RequestOptions<T, M = unknown> = {
  /** Parameter query; otomatis diubah ke snake_case dan dibuang bila kosong. */
  params?: QueryInput;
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
        ? await (mock as MockResolver<T, M>)(options.params)
        : (mock as ApiEnvelope<T, M> | T);

    return unwrapResponse<T, M>(payload);
  }

  const response = await apiClient.get<ApiEnvelope<T, M> | T>(path, {
    params: buildQueryParams(options.params),
  });

  return unwrapResponse<T, M>(response.data);
}
