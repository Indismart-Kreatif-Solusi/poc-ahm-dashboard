import { BookOpen, CircleQuestionMark, Headphones, type LucideIcon } from "lucide-react";

/**
 * Alamat admin sistem untuk tautan "Hubungi admin sistem".
 * TODO: ganti dengan alamat resmi tim sebelum rilis.
 */
export const ADMIN_EMAIL = "admin@ahm.co.id";

export type HelpItem = {
  key: string;
  title: string;
  description: string;
  icon: LucideIcon;
  href: string;
  /** `true` = tautan keluar (mailto), dibuka langsung tanpa Next router. */
  external?: boolean;
};

/**
 * Isi kartu Pusat Bantuan (Figma: AHM - Pengaturan). Teks judul & keterangan
 * mengikuti desain apa adanya, jadi cukup diubah di sini bila copy-nya berubah.
 */
export const HELP_ITEMS: HelpItem[] = [
  {
    key: "guide",
    title: "Panduan penggunaan",
    description: "Cara membaca dashboard, filter periode, dan history deteksi",
    icon: BookOpen,
    href: "/help",
  },
  {
    key: "faq",
    title: "Pertanyaan umum (FAQ)",
    description: "Kamera offline, angka okupansi tidak sesuai, dan lainnya",
    icon: CircleQuestionMark,
    href: "/help",
  },
  {
    key: "contact",
    title: "Hubungi admin sistem",
    description: "Untuk reset password atau kendala akses",
    icon: Headphones,
    href: `mailto:${ADMIN_EMAIL}`,
    external: true,
  },
];
