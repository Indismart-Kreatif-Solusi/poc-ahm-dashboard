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
import { Switch } from "@/components/ui/switch";
import { useSaveCamera } from "@/features/cctv/hooks/use-save-camera";
import type { Camera, CameraPayload } from "@/features/cctv/types";
import { fieldErrorsOf } from "@/features/live-view/utils";
import type { Zone } from "@/features/zones/types";

type CameraFormDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Terisi = Modal/Edit Kamera, kosong = Modal/Tambah Kamera. */
  camera: Camera | null;
  zones: Zone[];
};

/** Modal Tambah / Edit Kamera — C2 `POST /cameras`, C3 `PUT /cameras/{id}`. */
export function CameraFormDialog({ open, onOpenChange, camera, zones }: CameraFormDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{camera ? `Edit kamera · ${camera.code}` : "Tambah kamera"}</DialogTitle>
          <DialogDescription>
            {camera
              ? "Perubahan langsung dipakai di Live View setelah disimpan."
              : "Kamera baru akan muncul di Live View setelah disimpan."}
          </DialogDescription>
        </DialogHeader>
        {/* Form di dalam DialogContent: ikut di-unmount saat modal ditutup, jadi isinya ter-reset */}
        <CameraForm camera={camera} zones={zones} onDone={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}

type Errors = Partial<Record<keyof CameraPayload, string>>;

function validate(values: CameraPayload): Errors {
  const errors: Errors = {};
  const name = values.name.trim();
  const url = values.stream_url.trim();

  if (!name) errors.name = "Nama kamera wajib diisi";
  else if (name.length > 100) errors.name = "Maksimal 100 karakter";
  if (!url) errors.stream_url = "Stream URL wajib diisi";
  else if (url.length > 500) errors.stream_url = "Maksimal 500 karakter";
  else if (!/^(rtsp|https?):\/\//i.test(url)) {
    errors.stream_url = "Gunakan skema rtsp://, http://, atau https://";
  }
  if (!values.zone_id) errors.zone_id = "Zona wajib dipilih";

  return errors;
}

function CameraForm({
  camera,
  zones,
  onDone,
}: {
  camera: Camera | null;
  zones: Zone[];
  onDone: () => void;
}) {
  const save = useSaveCamera();
  const [values, setValues] = useState<CameraPayload>({
    name: camera?.name ?? "",
    stream_url: camera?.stream_url ?? "",
    zone_id: camera?.zone.id ?? 0,
    is_active: camera?.is_active ?? true,
  });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string>();

  const set = <K extends keyof CameraPayload>(key: K, value: CameraPayload[K]) => {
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
        id: camera?.id,
        payload: { ...values, name: values.name.trim(), stream_url: values.stream_url.trim() },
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
      <FormField
        id="camera-name"
        label="Nama kamera"
        hint="Maksimal 100 karakter"
        error={errors.name}
      >
        <Input
          id="camera-name"
          value={values.name}
          onChange={(e) => set("name", e.target.value)}
          placeholder="mis. CAM-07 Blok Timur"
          maxLength={100}
          aria-invalid={Boolean(errors.name)}
          aria-describedby="camera-name-hint"
          autoFocus
        />
      </FormField>

      <FormField
        id="camera-url"
        label="Stream URL"
        hint="Alamat RTSP/HTTP kamera, maksimal 500 karakter"
        error={errors.stream_url}
      >
        <Input
          id="camera-url"
          value={values.stream_url}
          onChange={(e) => set("stream_url", e.target.value)}
          placeholder="rtsp://10.20.1.17:554/stream1"
          maxLength={500}
          className="font-mono text-[13px]"
          aria-invalid={Boolean(errors.stream_url)}
          aria-describedby="camera-url-hint"
        />
      </FormField>

      <FormField
        id="camera-zone"
        label="Zona"
        hint="Zona tempat kamera dipasang"
        error={errors.zone_id}
      >
        <Select
          value={values.zone_id ? String(values.zone_id) : undefined}
          onValueChange={(value) => set("zone_id", Number(value))}
        >
          <SelectTrigger
            id="camera-zone"
            className="h-10 w-full"
            aria-invalid={Boolean(errors.zone_id)}
            aria-describedby="camera-zone-hint"
          >
            <SelectValue placeholder="Pilih zona" />
          </SelectTrigger>
          <SelectContent>
            {zones.map((zone) => (
              <SelectItem key={zone.id} value={String(zone.id)}>
                {zone.name} · {zone.type_label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </FormField>

      <label
        htmlFor="camera-active"
        className="flex cursor-pointer items-center justify-between gap-4 rounded-lg bg-muted/70 px-3 py-2.5"
      >
        <span className="grid gap-0.5">
          <span className="text-xs font-medium">Kamera aktif</span>
          <span className="text-xs text-muted-foreground">
            Matikan jika kamera sedang dalam perbaikan
          </span>
        </span>
        <Switch
          id="camera-active"
          checked={values.is_active}
          onCheckedChange={(checked) => set("is_active", checked)}
        />
      </label>

      <FormError message={formError} />

      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline" disabled={save.isPending}>
            Batal
          </Button>
        </DialogClose>
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? "Menyimpan…" : camera ? "Simpan perubahan" : "Simpan kamera"}
        </Button>
      </DialogFooter>
    </form>
  );
}
