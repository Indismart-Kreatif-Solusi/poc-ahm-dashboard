import { NextResponse, type NextRequest } from "next/server";

import { SESSION_COOKIE } from "@/features/auth/constants";

/**
 * Penjaga rute di sisi server (pengganti `middleware.ts` di Next.js 16).
 *
 * Cookie `ahm_session` hanya penanda "sudah login" — token tetap di
 * localStorage. Dengan begitu keputusan redirect tidak bergantung pada
 * JavaScript client, sehingga halaman dashboard tidak sempat tampil
 * sebelum pengguna benar-benar masuk.
 */
const LOGIN_PATH = "/login";
const DASHBOARD_PATH = "/dashboard";

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const isLoggedIn = Boolean(request.cookies.get(SESSION_COOKIE)?.value);

  // Sudah login tapi membuka /login -> langsung ke Dashboard.
  if (pathname === LOGIN_PATH) {
    return isLoggedIn
      ? NextResponse.redirect(new URL(DASHBOARD_PATH, request.url))
      : NextResponse.next();
  }

  // Belum login -> semua halaman aplikasi dialihkan ke /login.
  if (!isLoggedIn) {
    return NextResponse.redirect(new URL(LOGIN_PATH, request.url));
  }

  return NextResponse.next();
}

export const config = {
  // Lewati aset statis dan file publik; sisanya dijaga.
  matcher: ["/((?!api|_next/static|_next/image|images|favicon.ico|icon.png).*)"],
};
