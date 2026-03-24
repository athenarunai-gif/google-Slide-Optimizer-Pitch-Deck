const ISSUE_LABELS: Record<string, string> = {
  too_much_text: "Too much text",
  missing_header: "Missing header",
  weak_headline: "Weak headline",
  no_call_to_action: "No call to action",
  missing_narrative: "Missing narrative",
  inconsistent_structure: "Inconsistent structure",
}

const SEVERITY_STYLES: Record<string, string> = {
  low: "bg-gray-100 text-gray-600",
  medium: "bg-amber-100 text-amber-700",
  high: "bg-orange-100 text-[#FF6131]",
}

interface Issue {
  issue_type: string
  severity: string
  description: string
  suggested_fix: string
}

interface Props {
  issue: Issue
  slideIndex: number
}

export function SuggestionCard({ issue, slideIndex }: Props) {
  return (
    <div className="rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-5
                    transition-all hover:-translate-y-0.5 hover:shadow-sm">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-[var(--text-muted)]">Slide {slideIndex + 1}</span>
          <span className="font-medium text-[var(--text-primary)]">
            {ISSUE_LABELS[issue.issue_type] ?? issue.issue_type}
          </span>
        </div>
        <span className={`rounded-full px-2 py-0.5 text-xs font-semibold capitalize ${SEVERITY_STYLES[issue.severity] ?? ""}`}>
          {issue.severity}
        </span>
      </div>
      <p className="mb-3 text-sm text-[var(--text-secondary)]">{issue.description}</p>
      <div className="rounded-lg bg-[var(--surface-bg)] p-3">
        <p className="mb-1 text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">Suggested fix</p>
        <p className="text-sm text-[var(--text-primary)]">{issue.suggested_fix}</p>
      </div>
    </div>
  )
}
