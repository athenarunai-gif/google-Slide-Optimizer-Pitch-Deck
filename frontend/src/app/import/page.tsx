import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Import | Slide Optimizer",
};

export default function ImportPage() {
  return (
    <section className="p-8">
      <header className="mb-8">
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">Import Presentation</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Connect your Google account and select a presentation to analyse.
        </p>
      </header>

      <article className="max-w-lg rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-8">
        <p className="text-sm text-[var(--text-muted)]">
          Import UI coming in Phase 2. The backend endpoint{" "}
          <code className="rounded bg-gray-100 px-1 py-0.5 text-xs font-mono dark:bg-white/10">
            POST /api/slides/import
          </code>{" "}
          is ready.
        </p>
      </article>
    </section>
  );
}
