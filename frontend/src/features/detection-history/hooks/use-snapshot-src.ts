"use client";

import { useState } from "react";

/**
 * Gambar placeholder untuk snapshot yang tidak bisa dimuat.
 *
 * `snapshot_url`/`thumbnail_url` berasal dari object storage. Di data demo
 * host-nya belum tentu bisa dijangkau (atau filenya memang belum ada), jadi
 * gambar aset lokal ini dipakai sebagai ganti daripada ikon rusak.
 */
export const SNAPSHOT_PLACEHOLDER = "/images/snapshots/snapshot-placeholder.svg";

/**
 * Sumber gambar snapshot, jatuh ke placeholder saat gagal dimuat.
 *
 * Yang disimpan hanya URL yang gagal, bukan hasil akhirnya, supaya `src` bisa
 * dihitung saat render dan otomatis mencoba lagi kalau `url` berubah (mis.
 * dialog dibuka untuk deteksi lain) tanpa perlu `useEffect`.
 */
export function useSnapshotSrc(url: string | null | undefined) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);

  const src = !url || failedUrl === url ? SNAPSHOT_PLACEHOLDER : url;

  function onError() {
    if (url) setFailedUrl(url);
  }

  return { src, onError, isPlaceholder: src === SNAPSHOT_PLACEHOLDER };
}
