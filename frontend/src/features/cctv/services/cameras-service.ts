import type { Camera, CameraPayload, CamerasMeta, CameraStream } from "@/features/cctv/types";
import { send, type QueryInput } from "@/lib/api";
import { fetchWithMeta, fetchWithMock } from "@/lib/fetcher";
import {
  mockCameras,
  mockCameraStream,
  mockCreateCamera,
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

/** C5 — URL playback (HLS) dari media server untuk satu kamera. */
export function getCameraStream(id: number) {
  return fetchWithMock<CameraStream>(`${CAMERAS_ENDPOINT}/${id}/stream`, () =>
    mockCameraStream(id),
  );
}
