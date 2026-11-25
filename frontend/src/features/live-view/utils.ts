import type { Camera } from "@/features/cctv/types";
import { ApiError } from "@/lib/api";

/** "baru saja", "5 mnt lalu", "2 jam lalu" */
export function formatRelative(iso: string, now: Date): string {
  const diffSec = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 1000));
  if (diffSec < 90) return "baru saja";
  const minutes = Math.round(diffSec / 60);
  if (minutes < 60) return `${minutes} mnt lalu`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} jam lalu`;
  return `${Math.round(hours / 24)} hari lalu`;
}

/** "CAM-02 Area Tengah A" → "CAM-02 · Area Tengah A" */
export function cameraDisplayName(camera: Pick<Camera, "code" | "name">): string {
  const rest = camera.name.replace(camera.code, "").trim();
  return rest ? `${camera.code} · ${rest}` : camera.code;
}

/** Pesan error per field dari ApiError (400 VALIDATION_ERROR / 409 CONFLICT). */
export function fieldErrorsOf(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || !error.details) return {};
  return Object.fromEntries(
    error.details.filter((d) => d.field).map((d) => [d.field as string, d.message]),
  );
}
