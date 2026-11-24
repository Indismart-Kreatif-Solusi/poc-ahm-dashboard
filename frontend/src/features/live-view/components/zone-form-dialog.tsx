"use client";

import { useState } from "react";

import { FormError, FormField } from "@/components/shared/form-field";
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
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { fieldErrorsOf } from "@/features/live-view/utils";
import { useSaveZone } from "@/features/zones/hooks/use-save-zone";
import type { Zone, ZonePayload } from "@/features/zones/types";
import type { ZoneType } from "@/lib/api";

const ZONE_TYPE_OPTIONS: { value: ZoneType; label: string }[] = [
  { value: "parking", label: "Parkir" },
  { value: "entry_access", label: "Akses masuk" },
  { value: "exit_access", label: "Akses keluar" },
];

type ZoneFormDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Terisi = Modal/Edit Zona, kosong = tambah zona. */
  zone: Zone | null;
};

/** Modal Tambah / Edit Zona — Z2 `POST /zones`, Z3 `PUT /zones/{id}`. */
export function ZoneFormDialog({ open, onOpenChange, zone }: ZoneFormDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{zone ? `Edit zona · ${zone.name}` : "Tambah zona"}</DialogTitle>
          <DialogDescription>
            Kapasitas dipakai untuk menghitung okupansi dan prediksi.
          </DialogDescription>
        </DialogHeader>
        <ZoneForm zone={zone} onDone={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}

type FormValues = { name: string; type: ZoneType | ""; capacity: string };
type Errors = Partial<Record<keyof ZonePayload, string>>;

function validate(values: FormValues): Errors {
  const errors: Errors = {};
  const name = values.name.trim();
  const capacity = Number(values.capacity);

  if (!name) errors.name = "Nama zona wajib diisi";
  else if (name.length > 100) errors.name = "Maksimal 100 karakter";
  if (!values.type) errors.type = "Tipe zona wajib dipilih";
  if (!values.capacity || !Number.isInteger(capacity) || capacity < 1) {
    errors.capacity = "Isi angka bulat minimal 1";
  }

  return errors;
}

function ZoneForm({ zone, onDone }: { zone: Zone | null; onDone: () => void }) {
  const save = useSaveZone();
  const [values, setValues] = useState<FormValues>({
    name: zone?.name ?? "",
    type: zone?.type ?? "",
    capacity: zone ? String(zone.capacity) : "",
  });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string>();

  const set = <K extends keyof FormValues>(key: K, value: FormValues[K]) => {
    setValues((prev) => ({ ...prev, [key]: value }));
    setErrors((prev) => ({ ...prev, [key]: undefined }));
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const clientErrors = validate(values);
    setErrors(clientErrors);
    setFormError(undefined);
    if (Object.keys(clientErrors).length) return;

    save.mutate(
      {
        id: zone?.id,
        payload: {
          name: values.name.trim(),
          type: values.type as ZoneType,
          capacity: Number(values.capacity),
        },
      },
      {
        onSuccess: onDone,
        onError: (error) => {
          const fieldErrors = fieldErrorsOf(error);
          setErrors(fieldErrors);
          if (!Object.keys(fieldErrors).length) setFormError(error.message);
        },
      },
    );
  };

  return (
    <form onSubmit={handleSubmit} className="grid gap-4" noValidate>
      <FormField id="zone-name" label="Nama zona" hint="Maksimal 100 karakter" error={errors.name}>
        <Input
          id="zone-name"
          value={values.name}
          onChange={(e) => set("name", e.target.value)}
          placeholder="mis. Blok Timur"
          maxLength={100}
          aria-invalid={Boolean(errors.name)}
          aria-describedby="zone-name-hint"
          autoFocus
        />
      </FormField>

      <div className="grid gap-4 sm:grid-cols-[1fr_160px]">
        <FormField
          id="zone-type"
          label="Tipe zona"
          hint="Parkir / Akses masuk / Akses keluar"
          error={errors.type}
        >
          <Select
            value={values.type || undefined}
            onValueChange={(value) => set("type", value as ZoneType)}
          >
            <SelectTrigger
              id="zone-type"
              className="h-10 w-full"
              aria-invalid={Boolean(errors.type)}
              aria-describedby="zone-type-hint"
            >
              <SelectValue placeholder="Pilih tipe" />
            </SelectTrigger>
            <SelectContent>
              {ZONE_TYPE_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </FormField>

        <FormField id="zone-capacity" label="Kapasitas" hint="Angka bulat" error={errors.capacity}>
          <div className="relative">
            <Input
              id="zone-capacity"
              type="number"
              inputMode="numeric"
              min={1}
              step={1}
              value={values.capacity}
              onChange={(e) => set("capacity", e.target.value)}
              className="pr-14"
              aria-invalid={Boolean(errors.capacity)}
              aria-describedby="zone-capacity-hint"
            />
            <span className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-xs text-muted-foreground">
              orang
            </span>
          </div>
        </FormField>
      </div>

      <FormError message={formError} />

      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline" disabled={save.isPending}>
            Batal
          </Button>
        </DialogClose>
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? "Menyimpan…" : zone ? "Simpan perubahan" : "Simpan zona"}
        </Button>
      </DialogFooter>
    </form>
  );
}
