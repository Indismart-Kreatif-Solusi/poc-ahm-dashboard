import type { Zone, ZonePayload, ZonesMeta } from "@/features/zones/types";
import { ApiError, type ApiEnvelope, type ApiErrorDetail, type ZoneType } from "@/lib/api";
import type { MockResolver } from "@/lib/api/client";

import camerasSeed from "@/mocks/cameras.json";
import seedFile from "@/mocks/zones.json";

/**
 * Simulator endpoint zona (Z1 list, Z2 tambah, Z3 ubah) untuk mode mock.
 *
 * Data awal dari `zones.json`, lalu disimpan di memori supaya tambah/edit zona
 * di halaman Live View langsung terlihat (sampai halaman di-refresh).
 * Validasi mengikuti aturan kontrak: nama wajib & unik (≤ 100), tipe enum, kapasitas ≥ 1.
 * Modul ini hanya dipakai saat `USE_MOCK=true` dan bisa dihapus begitu backend siap.
 */

export const ZONE_TYPE_LABEL: Record<ZoneType, string> = {
  parking: "Parkir",
  entry_access: "Akses masuk",
  exit_access: "Akses keluar",
};

const zones: Zone[] = (seedFile as unknown as { data: Zone[] }).data.map((zone) => ({ ...zone }));

/** Dipakai mock kamera untuk mengisi `zone` (ZoneRef). */
export function findMockZone(id: number) {
  return zones.find((zone) => zone.id === id);
}

/**
 * Apakah zona masih punya kamera?
 *
 * Mock tidak bisa membaca state kamera di `cameras-mock` (modul itu sudah
 * mengimpor file ini — akan jadi circular import). Yang dibaca cukup data
 * awal `cameras.json`: tambah kamera di mode mock memang tidak bertahan
 * setelah refresh, jadi aturan 409 ini cukup untuk menguji jalur error.
 */
function hasMockCameraInZone(zoneId: number) {
  const seed = camerasSeed as unknown as { data: { zone: { id: number } }[] };
  return seed.data.some((camera) => camera.zone.id === zoneId);
}

function validate(body: unknown, currentId?: number): ZonePayload {
  const input = (body ?? {}) as Partial<ZonePayload>;
  const name = typeof input.name === "string" ? input.name.trim() : "";
  const details: ApiErrorDetail[] = [];

  if (!name) details.push({ field: "name", message: "Nama zona wajib diisi" });
  else if (name.length > 100) details.push({ field: "name", message: "Maksimal 100 karakter" });
  if (!input.type || !(input.type in ZONE_TYPE_LABEL)) {
    details.push({ field: "type", message: "Tipe zona wajib dipilih" });
  }
  if (!Number.isInteger(input.capacity) || (input.capacity as number) < 1) {
    details.push({ field: "capacity", message: "Kapasitas harus angka bulat minimal 1" });
  }
  if (details.length) {
    throw new ApiError(details[0].message, { code: "VALIDATION_ERROR", status: 400, details });
  }

  const duplicate = zones.some(
    (zone) => zone.id !== currentId && zone.name.toLowerCase() === name.toLowerCase(),
  );
  if (duplicate) {
    throw new ApiError("Nama zona sudah dipakai", {
      code: "CONFLICT",
      status: 409,
      details: [{ field: "name", message: "Nama zona sudah dipakai" }],
    });
  }

  return { name, type: input.type as ZoneType, capacity: input.capacity as number };
}

export const mockZones: MockResolver<Zone[], ZonesMeta> = (params) => {
  const data = params?.type ? zones.filter((zone) => zone.type === params.type) : zones;

  return {
    success: true,
    data: data.map((zone) => ({ ...zone })),
    meta: {
      total: data.length,
      total_capacity: data.reduce((sum, zone) => sum + zone.capacity, 0),
    },
  };
};

export function mockCreateZone(body: unknown): ApiEnvelope<Zone> {
  const payload = validate(body);
  const zone: Zone = {
    id: Math.max(0, ...zones.map((item) => item.id)) + 1,
    ...payload,
    type_label: ZONE_TYPE_LABEL[payload.type],
  };
  zones.push(zone);

  return { success: true, data: { ...zone } };
}

export function mockUpdateZone(id: number, body: unknown): ApiEnvelope<Zone> {
  const zone = zones.find((item) => item.id === id);
  if (!zone) throw new ApiError("Zona tidak ditemukan", { code: "NOT_FOUND", status: 404 });

  const payload = validate(body, id);
  Object.assign(zone, payload, { type_label: ZONE_TYPE_LABEL[payload.type] });

  return { success: true, data: { ...zone } };
}

export function mockDeleteZone(id: number): ApiEnvelope<null> {
  const index = zones.findIndex((item) => item.id === id);
  if (index === -1) {
    throw new ApiError("Zona tidak ditemukan", { code: "NOT_FOUND", status: 404 });
  }

  // Backend menolak (409) kalau zona masih punya kamera. Mock meniru aturan
  // yang sama supaya jalur error di UI bisa diuji tanpa menyalakan backend.
  if (hasMockCameraInZone(id)) {
    throw new ApiError("Zona masih dipakai kamera", { code: "CONFLICT", status: 409 });
  }

  zones.splice(index, 1);
  return { success: true, data: null };
}
