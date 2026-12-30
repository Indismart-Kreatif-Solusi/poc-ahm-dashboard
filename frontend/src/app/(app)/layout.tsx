import { AppShell } from "@/components/layout/app-shell";
import { SessionGuard } from "@/features/auth/components/session-guard";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <AppShell>
      <SessionGuard />
      {children}
    </AppShell>
  );
}
