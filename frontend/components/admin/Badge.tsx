import type { ApplicationStatus, Outcome } from "@/lib/generated/CaseDetail";
import { STATUS_LABEL } from "@/lib/status";

const OUTCOME_LABEL: Record<Outcome, { text: string; tone: string }> = {
  pass: { text: "Rules recommend: pass", tone: "success" },
  manual_review: { text: "Rules recommend: review", tone: "warning" },
  retry_pricing: { text: "Rules recommend: retry pricing", tone: "warning" },
  recollect: { text: "Rules recommend: collect again", tone: "warning" },
  reject: { text: "Rules recommend: reject", tone: "danger" },
};

export function OutcomeBadge({ outcome }: { outcome: Outcome | null }) {
  if (!outcome) return <span className="badge badge-neutral">No recommendation</span>;
  const { text, tone } = OUTCOME_LABEL[outcome];
  return <span className={`badge badge-${tone}`}>{text}</span>;
}

export function StatusBadge({ status }: { status: ApplicationStatus }) {
  return <span className="badge badge-neutral">{STATUS_LABEL[status]}</span>;
}
