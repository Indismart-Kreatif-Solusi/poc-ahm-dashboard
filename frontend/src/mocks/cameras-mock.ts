import type { Camera, CameraPayload, CamerasMeta, CameraStream } from "@/features/cctv/types";
import { ApiError, type ApiEnvelope, type ApiErrorDetail } from "@/lib/api";
import type { MockResolver } from "@/lib/api/client";

import seedFile from "@/mocks/cameras.json";
import { findMockZone } from "@/mocks/zones-mock";

/**
 * Simulator endpoint kamera (C1 list, C2 tambah, C3 ubah, C5 stream) untuk mode mock.
 *
 * Data awal dari `cameras.json`, disimpan di memori supaya tambah/edit kamera
 * langsung terlihat di grid & tabel. Validasi mengikuti aturan kontrak C2/C3.
 * Modul ini hanya dipakai saat `USE_MOCK=true` dan bisa dihapus begitu backend siap.
 */

const cameras: Camera[] = (seedFile as unknown as { data: Camera[] }).data.map((camera) => ({
  ...camera,
  zone: { ...camera.zone },
}));

/** Kamera yang di data awal memang offline (tetap offline walau diaktifkan lagi). */
const ALWAYS_OFFLINE = new Set(cameras.filter((c) => c.status === "offline").map((c) => c.id));

/**
 * Stream HLS publik untuk uji coba pemutar video. Di backend asli, `playback_url`
 * berasal dari media server yang mengonversi RTSP kamera ke HLS.
 */
const DEMO_HLS_STREAMS = [
  "https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8",
  "https://devstreaming-cdn.apple.com/videos/streaming/examples/img_bipbop_adv_example_fmp4/master.m3u8",
  "https://demo.unified-streaming.com/k8s/features/stable/video/tears-of-steel/tears-of-steel.ism/.m3u8",
];

const STREAM_TTL_MS = 60 * 60 * 1000;

function zoneRef(zoneId: number) {
  const zone = findMockZone(zoneId);
  if (!zone) return undefined;
  return { id: zone.id, name: zone.name, type: zone.type, type_label: zone.type_label };
}

/** Kode kamera diambil dari nama ("CAM-07 Blok Timur" → "CAM-07"), kalau tidak ada dibuat dari id. */
function cameraCode(name: string, id: number) {
  return name.match(/CAM-\d+/i)?.[0].toUpperCase() ?? `CAM-${String(id).padStart(2, "0")}`;
}

function meta(): CamerasMeta {
  const online = cameras.filter((camera) => camera.status === "online").length;
  return { total: cameras.length, online, offline: cameras.length - online };
}

function validate(body: unknown, currentId?: number): CameraPayload {
  const input = (body ?? {}) as Partial<CameraPayload>;
  const name = typeof input.name === "string" ? input.name.trim() : "";
  const streamUrl = typeof input.stream_url === "string" ? input.stream_url.trim() : "";
  const details: ApiErrorDetail[] = [];

  if (!name) details.push({ field: "name", message: "Nama kamera wajib diisi" });
  else if (name.length > 100) details.push({ field: "name", message: "Maksimal 100 karakter" });
  if (!streamUrl) details.push({ field: "stream_url", message: "Stream URL wajib diisi" });
  else if (streamUrl.length > 500) {
    details.push({ field: "stream_url", message: "Maksimal 500 karakter" });
  } else if (!/^(rtsp|https?):\/\//i.test(streamUrl)) {
    details.push({ field: "stream_url", message: "Gunakan skema rtsp://, http://, atau https://" });
  }
  if (!input.zone_id) details.push({ field: "zone_id", message: "Zona wajib dipilih" });
  else if (!findMockZone(input.zone_id)) {
    details.push({ field: "zone_id", message: "Zona tidak ditemukan" });
  }
  if (details.length) {
    throw new ApiError(details[0].message, { code: "VALIDATION_ERROR", status: 400, details });
  }

  const duplicate = cameras.some(
    (camera) => camera.id !== currentId && camera.name.toLowerCase() === name.toLowerCase(),
  );
  if (duplicate) {
    throw new ApiError("Nama kamera sudah dipakai", {
      code: "CONFLICT",
      status: 409,
      details: [{ field: "name", message: "Nama kamera sudah dipakai" }],
    });
  }

  return {
    name,
    stream_url: streamUrl,
    zone_id: input.zone_id as number,
    is_active: input.is_active ?? true,
  };
}

const copy = (camera: Camera): Camera => ({ ...camera, zone: { ...camera.zone } });

export const mockCameras: MockResolver<Camera[], CamerasMeta> = (params) => {
  let data = cameras;
  if (params?.zoneId) data = data.filter((camera) => camera.zone.id === params.zoneId);

  // Nama zona di kamera selalu mengikuti data zona terbaru (setelah Edit Zona)
  return {
    success: true,
    data: data.map((camera) => ({ ...copy(camera), zone: zoneRef(camera.zone.id) ?? camera.zone })),
    meta: meta(),
  };
};

export function mockCreateCamera(body: unknown): ApiEnvelope<Camera> {
  const payload = validate(body);
  const id = Math.max(0, ...cameras.map((camera) => camera.id)) + 1;
  const camera: Camera = {
    id,
    code: cameraCode(payload.name, id),
    name: payload.name,
    stream_url: payload.stream_url,
    is_active: payload.is_active,
    status: payload.is_active ? "online" : "offline",
    last_seen_at: payload.is_active ? new Date().toISOString() : null,
    zone: zoneRef(payload.zone_id)!,
  };
  cameras.push(camera);

  return { success: true, data: copy(camera) };
}

export function mockUpdateCamera(id: number, body: unknown): ApiEnvelope<Camera> {
  const camera = cameras.find((item) => item.id === id);
  if (!camera) throw new ApiError("Kamera tidak ditemukan", { code: "NOT_FOUND", status: 404 });

  const payload = validate(body, id);
  Object.assign(camera, {
    name: payload.name,
    code: cameraCode(payload.name, id),
    stream_url: payload.stream_url,
    is_active: payload.is_active,
    zone: zoneRef(payload.zone_id)!,
    // Status dihitung sistem: nonaktif = offline
    status: payload.is_active && !ALWAYS_OFFLINE.has(id) ? "online" : "offline",
  });

  return { success: true, data: copy(camera) };
}

export function mockCameraStream(id: number): ApiEnvelope<CameraStream> {
  const camera = cameras.find((item) => item.id === id);
  if (!camera) throw new ApiError("Kamera tidak ditemukan", { code: "NOT_FOUND", status: 404 });
  if (camera.status !== "online") {
    throw new ApiError("Kamera sedang offline", { code: "CONFLICT", status: 409 });
  }

  return {
    success: true,
    data: {
      camera_id: id,
      protocol: "hls",
      playback_url: DEMO_HLS_STREAMS[(id - 1) % DEMO_HLS_STREAMS.length],
      expires_at: new Date(Date.now() + STREAM_TTL_MS).toISOString(),
    },
  };
}
