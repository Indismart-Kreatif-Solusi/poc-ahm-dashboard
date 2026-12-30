import { getSession, saveSession } from "@/features/auth/session";
import { refreshTokenPair } from "@/features/auth/services/auth-service";

/**
 * Rotasi token yang sedang berjalan, atau `null`.
 *
 * Backend merotasi refresh token: token lama langsung tidak berlaku setelah
 * dipakai. Dua refresh paralel (halaman punya banyak card yang bisa kena 401
 * bersamaan) akan membuat yang kedua ditolak, lalu sesi ikut mati.
 * Karena itu semua pemanggil menunggu janji yang sama.
 */
let inflight: Promise<string> | null = null;

/**
 * Batas waktu setelah rotasi: selama ini panggilan baru tidak akan menyentuh
 * endpoint refresh lagi.
 *
 * Timer `SessionGuard` dan interceptor 401 bisa memicu rotasi berdekatan
 * (timer jalan saat `expiresAt` lewat, sementara request yang terlanjur
 * terkirim dengan token lama juga kena 401). Keduanya selesai di waktu yang
 * hampir sama, bukan benar-benar bersamaan — jadi `inflight` sudah kembali
 * `null` saat pemicu kedua datang. Karena backend merotasi refresh token,
 * refresh kedua itu memakai token yang baru saja diganti.
 *
 * Jendela ini membuat pemicu kedua memakai access token hasil rotasi pertama.
 */
const FRESH_WINDOW_MS = 5_000;

let rotatedAt = 0;

/**
 * Minta access token baru, sekali saja untuk semua pemanggil yang berbarengan.
 *
 * Mengembalikan access token yang baru dipakai untuk mengulang request.
 * Melempar bila sesi tidak ada, refresh gagal, atau server menolak.
 */
export function refreshSessionOnce(): Promise<string> {
  if (inflight) return inflight;

  // Rotasi baru saja terjadi: pakai token itu, jangan minta lagi.
  const session = getSession();
  if (session && Date.now() - rotatedAt < FRESH_WINDOW_MS) {
    return Promise.resolve(session.accessToken);
  }

  inflight = doRefresh().finally(() => {
    inflight = null;
  });

  return inflight;
}

async function doRefresh(): Promise<string> {
  const session = getSession();
  if (!session) throw new Error("Tidak ada sesi untuk di-refresh.");

  const pair = await refreshTokenPair(session.refreshToken);

  // `user` tidak ikut dikembalikan endpoint refresh; profil lama dipakai ulang.
  saveSession({
    ...session,
    accessToken: pair.access_token,
    refreshToken: pair.refresh_token,
    expiresAt: Date.now() + pair.expires_in * 1000,
  });

  rotatedAt = Date.now();

  return pair.access_token;
}

/**
 * Apakah error ini layak dicoba ulang setelah refresh?
 *
 * Hanya 401 dari backend yang menandakan token kedaluwarsa/dicabut. Timeout
 * dan gangguan jaringan bukan urusan refresh — sesi masih sah.
 */
export function isRefreshable(status?: number) {
  return status === 401;
}

/**
 * Siapkan modul ini untuk sesi baru (mis. setelah login).
 * Dipanggil `use-login` supaya jendela rotasi tidak ikut ke sesi berikutnya.
 */
export function resetRefreshState() {
  rotatedAt = 0;
  inflight = null;
}
