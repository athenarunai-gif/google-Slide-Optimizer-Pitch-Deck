import { LayoutDashboard, Upload, History } from "lucide-react";
import type { LucideIcon } from "lucide-react";

export interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
}

export interface AppShellConfig {
  appName: string;
  appTagline: string;
  navItems: NavItem[];
}

export const appShellConfig: AppShellConfig = {
  appName: "AthenaRun",
  appTagline: "Slide Optimizer",
  navItems: [
    {
      label: "Dashboard",
      href: "/dashboard",
      icon: LayoutDashboard,
    },
    {
      label: "Import",
      href: "/import",
      icon: Upload,
    },
    {
      label: "History",
      href: "/history",
      icon: History,
    },
  ],
};
