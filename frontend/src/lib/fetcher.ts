import { request, type MockResolver } from "@/lib/api/client";
import type { QueryInput } from "@/lib/api/params";
import type { ApiEnvelope } from "@/lib/api/types";

/** Sumber data mock: envelope siap pakai, atau fungsi yang meniru endpoint. */
export type MockSource<T, M = unknown> = ApiEnvelope<T, M> | T | MockResolver<T, M>;

/**
 * Ambil data lewat lapisan API dengan data mock berbentuk envelope kontrak.
 *
 * Nama fungsi dipertahankan supaya service yang sudah ada tidak perlu diubah
 * saat migrasi bertahap. Signature baru `params` dipakai bertahap per card.
 */
export async function fetchWithMock<T, M = unknown>(
  path: string,
  mockData: MockSource<T, M>,
  params?: QueryInput,
): Promise<T> {
  const { data } = await request<T, M>(path, { mock: mockData, params });

  return data;
}

/** Versi yang juga mengembalikan `meta` (mis. pagination pada list deteksi). */
export async function fetchWithMeta<T, M = unknown>(
  path: string,
  mockData: MockSource<T, M>,
  params?: QueryInput,
): Promise<{ data: T; meta?: M }> {
  return request<T, M>(path, { mock: mockData, params });
}
