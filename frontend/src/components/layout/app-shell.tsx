"use client";

import { useState } from "react";
import { Menu, X } from "lucide-react";

import { AhmLogo } from "@/components/layout/ahm-logo";
import { SidebarContent } from "@/components/layout/sidebar-content";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type AppShellProps = {
  children: React.ReactNode;
};

export function AppShell({ children }: AppShellProps) {
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <div className="min-h-screen bg-background lg:flex lg:gap-3 lg:p-3">
      {/* Sidebar desktop */}
      <aside className="hidden w-60 shrink-0 p-2 lg:sticky lg:top-3 lg:flex lg:h-[calc(100vh-1.5rem)] lg:flex-col">
        <SidebarContent />
      </aside>

      {/* Bar atas untuk tablet dan HP */}
      <div className="flex h-14 items-center justify-between border-b bg-card px-4 lg:hidden">
        <AhmLogo />
        <Button
          type="button"
          variant="ghost"
          size="icon-lg"
          className="size-11 text-brand-navy"
          aria-label="Buka menu"
          aria-controls="mobile-navigation"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen(true)}
        >
          <Menu className="size-5" aria-hidden="true" />
        </Button>
      </div>

      {/* Drawer menu untuk tablet dan HP */}
      <div
        inert={!menuOpen}
        className={cn("fixed inset-0 z-40 lg:hidden", !menuOpen && "pointer-events-none")}
      >
        <div
          onClick={() => setMenuOpen(false)}
          className={cn(
            "absolute inset-0 bg-brand-navy/40 transition-opacity",
            menuOpen ? "opacity-100" : "opacity-0",
          )}
        />
        <aside
          id="mobile-navigation"
          className={cn(
            "absolute inset-y-0 left-0 w-64 bg-background p-4 transition-transform",
            menuOpen ? "translate-x-0" : "-translate-x-full",
          )}
        >
          <div className="mb-2 flex justify-end">
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label="Tutup menu"
              onClick={() => setMenuOpen(false)}
            >
              <X />
            </Button>
          </div>
          <div className="h-[calc(100%-2.5rem)]">
            <SidebarContent onNavigate={() => setMenuOpen(false)} />
          </div>
        </aside>
      </div>

      {/* Konten utama */}
      <main className="min-w-0 flex-1 bg-card lg:rounded-2xl lg:border">
        <div className="p-4 sm:p-5 lg:p-6">{children}</div>
      </main>
    </div>
  );
}
