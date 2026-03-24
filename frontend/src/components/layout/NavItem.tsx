"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { LucideIcon } from "lucide-react";
import { clsx } from "clsx";

interface NavItemProps {
  href: string;
  label: string;
  icon: LucideIcon;
}

export function NavItem({ href, label, icon: Icon }: NavItemProps) {
  const pathname = usePathname();
  const isActive = pathname === href || pathname.startsWith(`${href}/`);

  return (
    <Link
      href={href}
      className={clsx(
        // Base — meets 44px touch target, spring physics
        "group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium",
        "min-h-[44px] transition-all duration-200",
        "hover:-translate-y-px hover:shadow-sm",
        "active:translate-y-px active:shadow-none",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-orange focus-visible:ring-offset-1",
        // Active indicator uses brand-orange left border
        isActive
          ? [
              "border-l-[3px] border-brand-orange pl-[calc(0.75rem-3px)]",
              "bg-brand-orange/8 text-brand-orange",
            ]
          : [
              "border-l-[3px] border-transparent",
              "text-[var(--text-secondary)]",
              "hover:bg-gray-100 hover:text-[var(--text-primary)]",
              "dark:hover:bg-white/5 dark:hover:text-white",
            ]
      )}
      aria-current={isActive ? "page" : undefined}
    >
      <Icon
        size={18}
        className={clsx(
          "shrink-0 transition-colors duration-200",
          isActive
            ? "text-brand-orange"
            : "text-[var(--text-muted)] group-hover:text-[var(--text-secondary)]"
        )}
        aria-hidden="true"
      />
      <span>{label}</span>

      {/* Active glow dot */}
      {isActive && (
        <span
          className="ml-auto h-1.5 w-1.5 rounded-full bg-brand-orange"
          aria-hidden="true"
        />
      )}
    </Link>
  );
}
