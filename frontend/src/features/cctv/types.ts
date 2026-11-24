import type { CameraStatus, ZoneRef } from "@/lib/api";

export type { CameraStatus };

/** Satu kamera sesuai kontrak C1 `GET /cameras`. */
export type Camera = {
  id: number;
  code: string;
  name: string;
  stream_url: string;
  /** Diatur admin lewat toggle "Kamera aktif". */
  is_active: boolean;
  /** Dihitung sistem dari heartbeat/koneksi stream, tidak dikirim dari form. */
  status: CameraStatus;
  last_seen_at: string | null;
  zone: ZoneRef;
};

/** `meta` pada response C1, untuk teks "(6 kamera · 5 online)". */
export type CamerasMeta = {
  total: number;
  online: number;
  offline: number;
};

/** Body C2 `POST /cameras` dan C3 `PUT /cameras/{id}` (Modal Tambah/Edit Kamera). */
export type CameraPayload = {
  name: string;
  stream_url: string;
  zone_id: number;
  is_active: boolean;
};

/** Protokol URL playback dari media server. */
export type StreamProtocol = "hls" | "webrtc" | "mjpeg";

/** C5 `GET /cameras/{id}/stream` — URL yang bisa diputar browser (RTSP dikonversi media server). */
export type CameraStream = {
  camera_id: number;
  protocol: StreamProtocol;
  playback_url: string;
  expires_at: string;
};
