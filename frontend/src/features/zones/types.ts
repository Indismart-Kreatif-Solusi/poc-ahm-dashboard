import type { ZoneType } from "@/lib/api";

/** Satu zona sesuai kontrak Z1 `GET /zones`. */
export type Zone = {
  id: number;
  name: string;
  type: ZoneType;
  type_label: string;
  capacity: number;
};

/** Body Z2 `POST /zones` dan Z3 `PUT /zones/{id}` (Modal Edit Zona). */
export type ZonePayload = {
  name: string;
  type: ZoneType;
  capacity: number;
};

/** `meta` pada response Z1. */
export type ZonesMeta = {
  total: number;
  total_capacity: number;
};
