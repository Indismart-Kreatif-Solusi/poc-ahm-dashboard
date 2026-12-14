import { notFound } from "next/navigation";

import { PLACEHOLDER_ITEMS } from "@/components/layout/nav-config";

type PlaceholderPageProps = {
  params: Promise<{ slug: string }>;
};

// Rute yang sudah punya halaman sendiri (folder di app/(app)), jadi tidak dilayani placeholder.
// Urutan mengikuti menu sidebar. Setiap halaman baru WAJIB ditambahkan di sini,
// kalau tidak, rute yang sama juga akan dibuatkan halaman placeholder.
const IMPLEMENTED_ROUTES = [
  "/dashboard",
  "/live-view",
  "/area-map",
  "/occupancy",
  "/violations",
  "/prediction",
  "/settings",
];

// Hanya slug yang dikenal yang valid, selain itu 404
export const dynamicParams = false;

export function generateStaticParams() {
  return PLACEHOLDER_ITEMS.filter((item) => !IMPLEMENTED_ROUTES.includes(item.href)).map(
    (item) => ({
      slug: item.href.slice(1),
    }),
  );
}

export default async function PlaceholderPage({ params }: PlaceholderPageProps) {
  const { slug } = await params;
  const item = PLACEHOLDER_ITEMS.find((navItem) => navItem.href === `/${slug}`);

  if (!item) {
    notFound();
  }

  const Icon = item.icon;

  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-3 text-center">
      <Icon className="size-10 text-muted-foreground" />
      <h1 className="text-xl font-semibold text-brand-navy">{item.label}</h1>
      <p className="text-sm text-muted-foreground">Halaman ini akan segera hadir.</p>
    </div>
  );
}
