import type { Zone, ZonePayload, ZonesMeta } from "@/features/zones/types";
import { ApiError, type ApiEnvelope, type ApiErrorDetail, type ZoneType } from "@/lib/api";
import type { MockResolver } from "@/lib/api/client";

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
