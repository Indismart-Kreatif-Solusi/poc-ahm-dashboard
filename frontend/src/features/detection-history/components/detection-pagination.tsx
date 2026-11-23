"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { PAGE_SIZE_OPTIONS } from "@/features/detection-history/constants";
import { pageList } from "@/features/detection-history/utils";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

type DetectionPaginationProps = {
  page: number;
  perPage: number;
  total: number;
  totalPages: number;
  onPageChange: (page: number) => void;
  onPerPageChange: (perPage: number) => void;
};

/**
 * Footer tabel History Deteksi: keterangan rentang baris, ukuran halaman,
 * dan tombol nomor halaman (1 … 3 4 5 … 560).
 */
export function DetectionPagination({
  page,
  perPage,
  total,
  totalPages,
  onPageChange,
  onPerPageChange,
}: DetectionPaginationProps) {
  const from = total === 0 ? 0 : (page - 1) * perPage + 1;
  const to = Math.min(page * perPage, total);

  return (
    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t pt-3">
      <p className="text-xs text-muted-foreground">
        Menampilkan{" "}
        <span className="font-medium text-foreground tabular-nums">
          {formatNumber(from)}–{formatNumber(to)}
        </span>{" "}
        dari <span className="font-medium text-foreground tabular-nums">{formatNumber(total)}</span>{" "}
        event
      </p>

      <div className="flex items-center gap-1">
        {/* Ukuran halaman disembunyikan di layar sangat sempit; tombol halaman lebih penting */}
        <div className="hidden sm:block">
          <Select
            value={String(perPage)}
            onValueChange={(value) => onPerPageChange(Number(value))}
          >
            <SelectTrigger size="sm" aria-label="Jumlah baris per halaman" className="text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent position="popper" align="end">
              {PAGE_SIZE_OPTIONS.map((option) => (
                <SelectItem key={option} value={String(option)}>
                  {option} / halaman
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <Button
          variant="outline"
          size="icon-xs"
          aria-label="Halaman sebelumnya"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
          className="bg-card sm:ml-2"
        >
          <ChevronLeft />
        </Button>

        {/* Nomor halaman: di layar sempit cukup "3 / 560", agar tidak berjubel */}
        <span className="px-1 text-xs text-muted-foreground tabular-nums sm:hidden">
          {page} / {totalPages}
        </span>

        <div className="hidden items-center gap-1 sm:flex">
          {pageList(page, totalPages).map((entry, index) =>
            entry === "gap" ? (
              <span
                key={`gap-${index}`}
                aria-hidden
                className="px-1 text-xs text-muted-foreground"
              >
                …
              </span>
            ) : (
              <Button
                key={entry}
                variant="ghost"
                size="icon-xs"
                aria-label={`Halaman ${entry}`}
                aria-current={entry === page ? "page" : undefined}
                onClick={() => onPageChange(entry)}
                className={cn(
                  "tabular-nums",
                  // Halaman aktif: kotak ungu berisi angka putih (Figma)
                  entry === page &&
                    "bg-brand-ungu font-semibold text-white hover:bg-brand-ungu hover:text-white",
                )}
              >
                {entry}
              </Button>
            ),
          )}
        </div>

        <Button
          variant="outline"
          size="icon-xs"
          aria-label="Halaman berikutnya"
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
          className="bg-card sm:ml-2"
        >
          <ChevronRight />
        </Button>
      </div>
    </div>
  );
}
