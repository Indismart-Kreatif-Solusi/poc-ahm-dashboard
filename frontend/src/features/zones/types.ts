import type { ZoneType } from "@/lib/api";

/** Satu zona sesuai kontrak Z1 `GET /zones`. */
export type Zone = {
  id: number;
  name: string;
  type: ZoneType;
  type_label: string;
  capacity: number;
};

/** `meta` pada response Z1. */
export type ZonesMeta = {
  total: number;
  total_capacity: number;
};
