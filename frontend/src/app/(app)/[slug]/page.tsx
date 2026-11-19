import { notFound } from "next/navigation";

import { ALL_NAV_ITEMS } from "@/components/layout/nav-config";

type PlaceholderPageProps = {
  params: Promise<{ slug: string }>;
};

// Hanya slug dari menu sidebar yang valid, selain itu 404
export const dynamicParams = false;

export function generateStaticParams() {
  return ALL_NAV_ITEMS.filter((item) => item.href !== "/dashboard").map((item) => ({
    slug: item.href.slice(1),
  }));
}

export default async function PlaceholderPage({ params }: PlaceholderPageProps) {
  const { slug } = await params;
  const item = ALL_NAV_ITEMS.find((navItem) => navItem.href === `/${slug}`);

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
