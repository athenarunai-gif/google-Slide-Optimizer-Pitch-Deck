import { redirect } from "next/navigation";

/**
 * Root route: redirect straight to /dashboard.
 * All substantive UI lives under /dashboard, /import, /history.
 */
export default function RootPage() {
  redirect("/dashboard");
}
