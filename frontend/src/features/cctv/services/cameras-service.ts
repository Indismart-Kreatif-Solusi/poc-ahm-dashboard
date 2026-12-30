import type { Camera, CameraPayload, CamerasMeta } from "@/features/cctv/types";
import { send, type QueryInput } from "@/lib/api";
import { fetchWithMeta } from "@/lib/fetcher";
import {
  mockCameras,
  mockCreateCamera,
  mockDeleteCamera,
  mockUpdateCamera,
} from "@/mocks/cameras-mock";

const CAMERAS_ENDPOINT = "/cameras";

/** C1 — daftar kamera (grid Live View, tabel Kamera). */
export function getCameras(params?: QueryInput) {
  return fetchWithMeta<Camera[], CamerasMeta>(CAMERAS_ENDPOINT, mockCameras, params);
}

/** C2 — tambah kamera (Modal Tambah Kamera). */
export async function createCamera(payload: CameraPayload) {
  const { data } = await send<Camera>("POST", CAMERAS_ENDPOINT, {
    body: payload,
    mock: mockCreateCamera,
  });
  return data;
}

/** C3 — ubah kamera (Modal Edit Kamera). */
export async function updateCamera(id: number, payload: CameraPayload) {
  const { data } = await send<Camera>("PUT", `${CAMERAS_ENDPOINT}/${id}`, {
    body: payload,
    mock: (body) => mockUpdateCamera(id, body),
  });
  return data;
}

/**
 * C4 — hapus kamera.
 *
 * Backend menjawab 204 (tanpa body). Bisa gagal dengan 403 (bukan admin),
 * 404 (kamera sudah tidak ada), atau 409 (kamera masih dipakai data terkait).
 */
export async function deleteCamera(id: number) {
  await send<null>("DELETE", `${CAMERAS_ENDPOINT}/${id}`, {
    mock: () => mockDeleteCamera(id),
  });
}
