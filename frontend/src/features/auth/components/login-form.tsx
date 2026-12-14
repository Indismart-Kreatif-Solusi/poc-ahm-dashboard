"use client";

import { Eye, EyeOff, Loader2, Lock, User } from "lucide-react";
import Image from "next/image";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useLogin } from "@/features/auth/hooks/use-login";
import { loginErrorMessage } from "@/features/auth/messages";
import { cn } from "@/lib/utils";

type FieldName = "username" | "password";
type FieldErrors = Partial<Record<FieldName, string>>;

/** Ikon kecil di dalam input, mengikuti Figma (kiri) dan toggle (kanan). */
const ICON_CLASS =
  "pointer-events-none absolute top-1/2 size-4 -translate-y-1/2 text-muted-foreground";

export function LoginForm({ notice }: { notice?: string }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});

  const { mutate, isPending, error, reset } = useLogin();

  // Error dari API ditampilkan di form, bukan sebagai toast, supaya tetap
  // terlihat berdampingan dengan field yang perlu diperbaiki.
  const formError = error ? loginErrorMessage(error) : null;

  function clearFieldError(field: FieldName) {
    setFieldErrors((current) => (current[field] ? { ...current, [field]: undefined } : current));
  }

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    reset();

    // Validasi field wajib sebelum request dikirim.
    const errors: FieldErrors = {};
    if (!username.trim()) errors.username = "Username wajib diisi.";
    if (!password) errors.password = "Password wajib diisi.";

    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) return;

    mutate({ username: username.trim(), password });
  }

  return (
    <div className="w-full max-w-[26rem] rounded-2xl bg-card px-8 pt-[54px] pb-[46px] shadow-lg ring-1 shadow-brand-navy/5 ring-foreground/5">
      <Image
        src="/images/ahm-logo-wordmark.png"
        alt="AHM"
        width={578}
        height={120}
        priority
        className="h-[11px] w-auto"
      />

      <h1 className="mt-6 text-xl font-bold tracking-tight text-brand-navy">Masuk ke AHM Safety</h1>
      <p className="mt-1 text-sm text-muted-foreground">Pemantauan okupansi &amp; safe zone.</p>

      {notice && (
        <p
          role="status"
          className="mt-4 rounded-md bg-brand-ungu/10 px-3 py-2 text-xs leading-relaxed text-brand-navy"
        >
          {notice}
        </p>
      )}

      <form onSubmit={handleSubmit} noValidate className="mt-4">
        <div className="space-y-1.5">
          <Label htmlFor="username" className="text-xs font-medium text-brand-navy">
            Username
          </Label>
          <div className="relative">
            <User className={cn(ICON_CLASS, "left-3")} aria-hidden />
            <Input
              id="username"
              name="username"
              type="text"
              value={username}
              onChange={(event) => {
                setUsername(event.target.value);
                clearFieldError("username");
              }}
              placeholder="Masukkan username"
              autoComplete="username"
              disabled={isPending}
              aria-invalid={Boolean(fieldErrors.username) || undefined}
              aria-describedby={fieldErrors.username ? "username-error" : undefined}
              className="h-[42px] pl-9"
            />
          </div>
          {fieldErrors.username && (
            <p id="username-error" className="text-xs text-status-danger">
              {fieldErrors.username}
            </p>
          )}
        </div>

        <div className="mt-6 space-y-1.5">
          <Label htmlFor="password" className="text-xs font-medium text-brand-navy">
            Password
          </Label>
          <div className="relative">
            <Lock className={cn(ICON_CLASS, "left-3")} aria-hidden />
            <Input
              id="password"
              name="password"
              type={showPassword ? "text" : "password"}
              value={password}
              onChange={(event) => {
                setPassword(event.target.value);
                clearFieldError("password");
              }}
              placeholder="Masukkan password"
              autoComplete="current-password"
              disabled={isPending}
              aria-invalid={Boolean(fieldErrors.password) || undefined}
              aria-describedby={fieldErrors.password ? "password-error" : undefined}
              className="h-[42px] pr-10 pl-9"
            />
            <button
              type="button"
              onClick={() => setShowPassword((visible) => !visible)}
              // Tetap bisa dipakai saat submit berjalan supaya pengguna bisa
              // memeriksa ulang password yang diketik.
              aria-label={showPassword ? "Sembunyikan password" : "Tampilkan password"}
              aria-pressed={showPassword}
              className="absolute top-1/2 right-2 -translate-y-1/2 rounded-md p-1.5 text-muted-foreground transition-colors hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none"
            >
              {showPassword ? (
                <EyeOff className="size-4" aria-hidden />
              ) : (
                <Eye className="size-4" aria-hidden />
              )}
            </button>
          </div>
          {fieldErrors.password && (
            <p id="password-error" className="text-xs text-status-danger">
              {fieldErrors.password}
            </p>
          )}
        </div>

        {formError && (
          <p
            role="alert"
            className="mt-4 rounded-md bg-status-danger/10 px-3 py-2 text-xs leading-relaxed text-status-danger"
          >
            {formError}
          </p>
        )}

        <Button
          type="submit"
          disabled={isPending}
          className="mt-5 h-[45px] w-full gap-2 text-sm font-medium"
        >
          {isPending && <Loader2 className="size-4 animate-spin" aria-hidden />}
          {isPending ? "Memproses…" : "Masuk"}
        </Button>
      </form>
    </div>
  );
}
