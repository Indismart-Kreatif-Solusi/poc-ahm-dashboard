"use client";

import { Loader2, Trash2 } from "lucide-react";

import { FormError } from "@/components/shared/form-field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ApiError } from "@/lib/api";

/**
 * Dialog konfirmasi hapus — dipakai bersama oleh kamera (C4) dan zona (Z4).
 *
 * Alasan dialog punya tampilan sendiri, bukan sekadar `window.confirm`:
 * penghapusan tidak selalu berhasil. Backend bisa menjawab 403 (bukan admin),
 * 404 (data sudah tidak ada), atau 409 (masih dipakai) — pesannya harus
 * terbaca di layar, bukan hilang di konsol.
 */
type ConfirmDeleteDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Mis. "Hapus kamera CAM-01?" */
  title: string;
  /** Kalimat penjelas: apa yang ikut terhapus atau tidak. */
  description: string;
  /** Nama objek, dipakai di pesan error bawaan. */
  entityLabel: string;
  isPending: boolean;
  error: Error | null;
  onConfirm: () => void;
};

/** Pesan ramah untuk penolakan backend yang sering terjadi saat menghapus. */
export function deleteErrorMessage(error: Error, entityLabel: string) {
  if (error instanceof ApiError) {
    if (error.status === 409) {
      return `${entityLabel} masih dipakai data terkait, jadi tidak bisa dihapus.`;
    }
    if (error.status === 404) {
      return `${entityLabel} sudah tidak ada. Muat ulang halaman.`;
    }
    if (error.status === 403) {
      return "Hanya admin yang boleh menghapus data ini.";
    }
  }
  return error.message || `Gagal menghapus ${entityLabel.toLowerCase()}.`;
}

export function ConfirmDeleteDialog({
  open,
  onOpenChange,
  title,
  description,
  entityLabel,
  isPending,
  error,
  onConfirm,
}: ConfirmDeleteDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent showCloseButton={false}>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>

        <FormError message={error ? deleteErrorMessage(error, entityLabel) : undefined} />

        <DialogFooter>
          <DialogClose asChild>
            <Button type="button" variant="outline" disabled={isPending}>
              Batal
            </Button>
          </DialogClose>
          <Button
            type="button"
            variant="destructive"
            disabled={isPending}
            onClick={onConfirm}
            className="gap-2"
          >
            {isPending ? (
              <>
                <Loader2 className="size-4 animate-spin" aria-hidden />
                Menghapus…
              </>
            ) : (
              <>
                <Trash2 className="size-4" aria-hidden />
                Hapus
              </>
            )}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
