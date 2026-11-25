"use client";

import { DashboardCard } from "@/components/shared/dashboard-card";
import { InitialsAvatar } from "@/components/shared/initials-avatar";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuthMe } from "@/features/auth/hooks/use-auth-me";
import { LogoutButton } from "@/features/settings/components/logout-button";
import { formatDateTimeWib } from "@/lib/format";

/**
 * Kartu kiri halaman Pengaturan: identitas pengguna yang sedang masuk.
 *
 * Sumber data `GET /auth/me` (A4) lewat `useAuthMe`, jadi sidebar dan kartu ini
 * berbagi satu cache. Saat memuat, kerangka kartu ditampilkan supaya tinggi
 * kartu tidak melompat.
 */
export function UserInfoCard() {
  const { data, isPending } = useAuthMe();

  return (
    <DashboardCard title="Informasi Pengguna" padding="md" className="h-full">
      {isPending || !data ? (
        <div className="flex flex-1 flex-col gap-5">
          <div className="flex items-center gap-4">
            <Skeleton className="size-16 rounded-full" />
            <div className="space-y-2">
              <Skeleton className="h-5 w-40" />
              <Skeleton className="h-4 w-32" />
            </div>
          </div>
          <Skeleton className="h-[98px] w-full rounded-lg" />
          <Skeleton className="h-10 w-full" />
        </div>
      ) : (
        <div className="flex flex-1 flex-col gap-[22px]">
          <div className="flex items-center gap-4">
            <InitialsAvatar initials={data.initials} className="size-16 text-lg" />
            <div className="min-w-0">
              <p className="truncate text-lg font-semibold text-brand-navy">{data.full_name}</p>
              <p className="truncate text-sm text-muted-foreground">
                {data.position} · {data.shift}
              </p>
            </div>
          </div>

          <dl className="divide-y divide-border rounded-lg bg-muted/60 px-4">
            <InfoRow label="Username" value={data.username} />
            <InfoRow label="Peran" value={data.role_label} />
            <InfoRow label="Login terakhir" value={formatDateTimeWib(data.last_login_at)} />
          </dl>

          {/* `mt-auto`: tombol menempel di bawah kartu walau isi kartu kanan lebih pendek. */}
          <div className="mt-auto">
            <LogoutButton />
          </div>
        </div>
      )}
    </DashboardCard>
  );
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-4 py-2">
      <dt className="shrink-0 text-xs text-muted-foreground">{label}</dt>
      <dd className="min-w-0 text-right text-xs font-medium text-brand-navy">{value}</dd>
    </div>
  );
}
