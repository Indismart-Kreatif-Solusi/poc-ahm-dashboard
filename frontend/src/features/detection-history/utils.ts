import type { Detection } from "@/features/detection-history/types";
import { formatDateTimeSeconds } from "@/lib/format";

export const DIRECTION_LABEL = { IN: "Masuk (IN)", OUT: "Keluar (OUT)" } as const;

const HEADERS = ["Waktu", "ID event", "Jenis", "Zona", "Kamera", "Arah", "Snapshot"];

const escapeCell = (value: string) => `"${value.replaceAll('"', '""')}"`;

/**
 * CSV untuk tombol "Ekspor CSV".
 * Selalu memakai tanda kutip supaya nama zona/kamera yang mengandung koma aman.
 */
export function toCsv(rows: Detection[]) {
  const lines = rows.map((row) =>
    [
      formatDateTimeSeconds(row.detected_at),
      row.event_code,
      row.type_label,
      row.zone.name,
      row.camera.name,
      row.direction ? DIRECTION_LABEL[row.direction] : "-",
      row.snapshot_url ?? "-",
    ]
      .map(escapeCell)
      .join(","),
  );

  return [HEADERS.map(escapeCell).join(","), ...lines].join("\r\n");
}

/** Unduh teks sebagai file. BOM dipakai agar Excel membaca UTF-8 dengan benar. */
export function downloadCsv(filename: string, content: string) {
  downloadBlobFile(filename, csvBlob(content));
}

/** Bungkus CSV jadi Blob. BOM dipakai agar Excel membaca UTF-8 dengan benar. */
export function csvBlob(content: string) {
  return new Blob([`\uFEFF${content}`], { type: "text/csv;charset=utf-8;" });
}

/** Unduh blob apa adanya, dipakai untuk CSV yang sudah disiapkan server. */
export function downloadBlobFile(filename: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");

  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

/**
 * Daftar halaman yang ditampilkan: 1 2 3 … 560.
 *
 * - Di dekat awal/akhir cukup tiga nomor + ujung yang jauh (mis. 1 2 3 … 560).
 * - Di tengah: tiga nomor awal, tetangga halaman aktif, tiga nomor akhir.
 * Hanya nomor yang benar-benar dipakai yang diambil, supaya deret seperti
 * 558 559 560 tidak ikut muncul saat sedang di halaman 1.
 */
export function pageList(current: number, total: number): (number | "gap")[] {
  if (total <= 7) return Array.from({ length: total }, (_, index) => index + 1);

  const edge = 3;
  const nearStart = current <= edge;
  const nearEnd = current > total - edge;

  const pages = new Set<number>();

  if (nearStart) {
    for (let page = 1; page <= edge; page += 1) pages.add(page);
    pages.add(total);
  } else if (nearEnd) {
    pages.add(1);
    for (let page = total - edge + 1; page <= total; page += 1) pages.add(page);
  } else {
    for (let page = 1; page <= edge; page += 1) pages.add(page);
    pages.add(current - 1);
    pages.add(current);
    pages.add(current + 1);
    for (let page = total - edge + 1; page <= total; page += 1) pages.add(page);
  }

  const sorted = [...pages].filter((page) => page >= 1 && page <= total).sort((a, b) => a - b);

  const result: (number | "gap")[] = [];

  sorted.forEach((page, index) => {
    if (index > 0 && page - sorted[index - 1] > 1) result.push("gap");
    result.push(page);
  });

  return result;
}
