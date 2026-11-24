// Tipe bersama untuk lapisan API.
// Semua bentuk mengikuti kontrak backend: { success, data, meta } dan { success: false, error }.

/** Response sukses dari backend. */
export type ApiEnvelope<T, M = unknown> = {
  success: true;
  data: T;
  meta?: M;
};

/** Kode error sesuai tabel kontrak (bagian 1). */
export type ApiErrorCode =
  | "VALIDATION_ERROR"
  | "UNAUTHORIZED"
  | "INVALID_CREDENTIALS"
  | "ACCOUNT_LOCKED"
  | "TOKEN_EXPIRED"
  | "FORBIDDEN"
  | "NOT_FOUND"
  | "CONFLICT"
  | "INTERNAL_ERROR"
  // Dipakai frontend saat mock untuk sebuah endpoint belum tersedia.
  | "MOCK_MISSING"
  // Jaringan mati / timeout sebelum server menjawab.
  | "NETWORK_ERROR";

export type ApiErrorDetail = {
  field?: string;
  message: string;
};

/** Response gagal dari backend. */
export type ApiErrorEnvelope = {
  success: false;
  error: {
    code: ApiErrorCode;
    message: string;
    details?: ApiErrorDetail[];
  };
};

/** Hasil yang sudah dibuka dari envelope, siap dipakai service/hook. */
export type ApiResult<T, M = unknown> = {
  data: T;
  meta?: M;
};

/**
 * Opsi periode pada dropdown header card (lihat kontrak bagian 1).
 * `live` hanya untuk card real-time.
 */
export type Period =
  | "live"
  | "today"
  | "yesterday"
  | "last_7_days"
  | "last_30_days"
  | "this_month"
  | "last_month"
  | "custom";

/** Granularitas bucket untuk endpoint timeseries. */
export type Granularity = "15m" | "hour" | "day";

/** Arah arus orang pada deteksi. */
export type Direction = "IN" | "OUT";

/** Pengelompokan endpoint V3 (violations/breakdown). */
export type BreakdownGroupBy = "type" | "zone" | "camera";

/** Jenis zona sesuai kontrak Z1. */
export type ZoneType = "parking" | "entry_access" | "exit_access";

/** Status okupansi zona: aman < 85%, waspada 85-89%, kritis >= 90%. */
export type OccupancyStatus = "safe" | "warning" | "critical";

/** Status kamera: dihitung sistem, bukan diisi dari form. */
export type CameraStatus = "online" | "offline";

/** Kategori deteksi (kolom Jenis di History Deteksi). */
export type DetectionType = "people_flow" | "safe_zone_violation";

/** Sub-jenis pelanggaran. `no_ppe` tetap ada walau out of scope (count 0). */
export type ViolationType = "restricted_zone" | "safety_line" | "no_ppe";

/** Meta pagination untuk endpoint list. */
export type PaginationMeta = {
  page: number;
  per_page: number;
  total: number;
  total_pages: number;
};

/** Objek zona yang dipakai berulang. */
export type ZoneRef = {
  id: number;
  name: string;
  type: ZoneType;
  type_label?: string;
};

/** Objek kamera yang dipakai berulang. */
export type CameraRef = {
  id: number;
  code: string;
  name: string;
  status: CameraStatus;
};
