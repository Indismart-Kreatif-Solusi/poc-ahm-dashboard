import type { Metadata } from "next";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { LoginForm } from "@/features/auth/components/login-form";
import { SESSION_COOKIE } from "@/features/auth/constants";

export const metadata: Metadata = {
  title: "Masuk | AHM Safety Dashboard",
};

/** Alasan diarahkan ke sini, dipakai untuk menampilkan keterangan di form. */
const NOTICE_BY_REASON: Record<string, string> = {
  expired: "Sesi Anda berakhir. Silakan masuk kembali untuk melanjutkan.",
};

type LoginPageProps = {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
};

export default async function LoginPage({ searchParams }: LoginPageProps) {
  // Jika sudah login, membuka /login langsung dialihkan ke Dashboard.
  // (`proxy.ts` juga menangani ini; pengecekan di sini menjaga kasus cookie
  //  dibuat setelah proxy berjalan, mis. lewat refresh.)
  const cookieStore = await cookies();

  if (cookieStore.get(SESSION_COOKIE)?.value) {
    redirect("/dashboard");
  }

  const { reason } = await searchParams;
  const notice = typeof reason === "string" ? NOTICE_BY_REASON[reason] : undefined;

  return (
    <>
      <LoginForm notice={notice} />
      <p className="mt-3 text-center text-xs text-muted-foreground">
        Lupa password? Hubungi admin sistem.
      </p>
    </>
  );
}
