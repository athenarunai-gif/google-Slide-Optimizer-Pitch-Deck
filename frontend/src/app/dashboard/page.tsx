import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Dashboard | Slide Optimizer",
};

export default function DashboardPage() {
  return (
    <section className="p-8">
      <header className="mb-8">
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">Dashboard</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Welcome to Slide Optimizer. Import a presentation to get started.
        </p>
      </header>

      {/* Placeholder bento grid — Phase 2 will populate with real data */}
      <article className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        {[
          { label: "Presentations", value: "0", hint: "imported" },
          { label: "Jobs Run", value: "0", hint: "analyses" },
          { label: "Slides Reviewed", value: "0", hint: "total slides" },
        ].map(({ label, value, hint }) => (
          <div
            key={label}
            className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-6
                       transition-all duration-200 ease-[var(--spring)]
                       hover:-translate-y-0.5 hover:shadow-md hover:border-brand-orange/30"
          >
            <p className="text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">
              {label}
            </p>
            <p className="mt-2 text-4xl font-bold text-[var(--text-primary)]">{value}</p>
            <p className="mt-0.5 text-xs text-[var(--text-secondary)]">{hint}</p>
          </div>
        ))}
      </article>

      {/* Getting started card */}
      <article className="mt-6 rounded-xl border border-brand-orange/20 bg-brand-orange/5 p-6">
        <h2 className="font-semibold text-[var(--text-primary)]">Get started</h2>
        <p className="mt-2 text-sm text-[var(--text-secondary)]">
          Go to{" "}
          <a
            href="/import"
            className="font-medium text-brand-orange underline-offset-2 hover:underline
                       focus-visible:rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-orange"
          >
            Import
          </a>{" "}
          to connect a Google Slides presentation and run your first analysis.
        </p>
      </article>
    </section>
  );
}
