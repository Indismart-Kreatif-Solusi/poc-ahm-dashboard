"use client";

import { LogOut, Loader2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { useLogout } from "@/features/auth/hooks/use-logout";

/**
 * Tombol "Keluar (Logout)" + dialog konfirmasi.
 *
 * Dialog dipakai karena tombolnya lebar penuh di dalam kartu, jadi rawan
 * terklik tanpa sengaja. Setelah dikonfirmasi, `useLogout` mengurus pembersihan
 * sesi dan redirect — apa pun hasil panggilan API-nya.
 */
export function LogoutButton() {
  const [open, setOpen] = useState(false);
  const { mutate, isPending } = useLogout();

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button type="button" variant="destructive" className="h-10 w-full gap-2">
          <LogOut className="size-4" aria-hidden />
          Keluar (Logout)
        </Button>
      </DialogTrigger>

      <DialogContent showCloseButton={false}>
        <DialogHeader>
          <DialogTitle>Keluar dari AHM Safety?</DialogTitle>
          <DialogDescription>
            Sesi di perangkat ini akan dihapus dan Anda kembali ke halaman login.
          </DialogDescription>
        </DialogHeader>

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
            onClick={() => mutate()}
            className="gap-2"
          >
            {isPending ? (
              <>
                <Loader2 className="size-4 animate-spin" aria-hidden />
                Memproses…
              </>
            ) : (
              "Keluar"
            )}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
