import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { HelpCenterCard } from "@/features/settings/components/help-center-card";
import { UserInfoCard } from "@/features/settings/components/user-info-card";

export const metadata: Metadata = {
  title: "Pengaturan | AHM Safety Dashboard",
};

/**
 * Halaman Pengaturan (task #46): informasi akun, pusat bantuan, dan logout.
 *
 * Grid mengikuti Figma: kartu kiri lebih sempit (45%) daripada kartu kanan (55%),
 * dan keduanya bertumpuk di layar kecil.
 */
export default function SettingsPage() {
  return (
    <div className="space-y-3">
      <div className="pb-1">
        <PageHeader
          title="Pengaturan"
          description="Informasi akun yang sedang masuk dan bantuan penggunaan."
          showUpdatedAt={false}
        />
      </div>

      <div className="grid items-stretch gap-4 lg:grid-cols-[45fr_55fr]">
        <UserInfoCard />
        <HelpCenterCard />
      </div>
    </div>
  );
}
