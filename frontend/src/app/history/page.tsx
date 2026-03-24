import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "History | Slide Optimizer",
};

export default function HistoryPage() {
  return (
    <section className="p-8">
      <header className="mb-8">
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">History</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Previous analysis jobs will appear here.
        </p>
      </header>

      <article className="max-w-lg rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-8">
        <p className="text-sm text-[var(--text-muted)]">
          Job history UI coming in Phase 2. Poll job status via{" "}
          <code className="rounded bg-gray-100 px-1 py-0.5 text-xs font-mono dark:bg-white/10">
            GET /api/jobs/&#123;job_id&#125;
          </code>
          .
        </p>
      </article>
    </section>
  );
}
