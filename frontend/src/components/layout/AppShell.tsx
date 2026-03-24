"use client";

import type { ReactNode } from "react";
import { AthenaLogo } from "@/components/ui/AthenaLogo";
import { NavItem } from "@/components/layout/NavItem";
import { appShellConfig } from "@/config/app-shell.config";

interface AppShellProps {
  children: ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  const { appTagline, navItems } = appShellConfig;

  return (
    <div className="flex h-screen overflow-hidden bg-[var(--surface-bg)]">
      {/* Sidebar */}
      <aside
        className="flex w-60 shrink-0 flex-col border-r border-[var(--surface-border)] bg-[var(--surface-sidebar)]"
        aria-label="Primary navigation"
      >
        {/* Brand header */}
        <header className="flex flex-col gap-0.5 border-b border-[var(--surface-border)] px-5 py-5">
          <AthenaLogo className="h-7 w-auto" />
          <p className="mt-1 text-xs font-semibold uppercase tracking-widest text-brand-orange">
            {appTagline}
          </p>
        </header>

        {/* Navigation */}
        <nav className="flex-1 overflow-y-auto px-3 py-4" aria-label="App sections">
          <ul className="flex flex-col gap-0.5" role="list">
            {navItems.map((item) => (
              <li key={item.href}>
                <NavItem
                  href={item.href}
                  label={item.label}
                  icon={item.icon}
                />
              </li>
            ))}
          </ul>
        </nav>

        {/* Footer */}
        <footer className="border-t border-[var(--surface-border)] px-5 py-4">
          <p className="text-xs text-[var(--text-muted)]">
            &copy; {new Date().getFullYear()} AthenaRun
          </p>
        </footer>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-y-auto" tabIndex={-1}>
        {children}
      </main>
    </div>
  );
}
