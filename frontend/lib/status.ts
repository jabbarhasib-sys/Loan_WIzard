import type { ApplicationStatus } from "./generated/ApplicationView";

export type QueueFilter =
  | "manual_review"
  | "approved_for_offer"
  | "rejected"
  | "recollecting"
  | "all";

export const QUEUE_FILTERS: { value: QueueFilter; label: string }[] = [
  { value: "manual_review", label: "Waiting for review" },
  { value: "approved_for_offer", label: "Approved" },
  { value: "rejected", label: "Rejected" },
  { value: "recollecting", label: "Sent back to applicant" },
  { value: "all", label: "All cases" },
];

const EDITABLE: ReadonlySet<ApplicationStatus> = new Set<ApplicationStatus>([
  "in_progress",
  "recollecting",
]);

/** Only these states accept changes from the applicant. Mirrors the backend guard. */
export const isEditable = (status: ApplicationStatus): boolean => EDITABLE.has(status);

// Record<ApplicationStatus, ...> makes the compiler flag a missing entry whenever the
// backend enum gains a value and the types are regenerated.
export const STATUS_LABEL: Record<ApplicationStatus, string> = {
  in_progress: "In progress",
  recollecting: "Sent back to applicant",
  manual_review: "Waiting for review",
  approved_for_offer: "Approved by a reviewer",
  rejected: "Rejected by a reviewer",
  offer_ready: "Offer ready",
  offer_accepted: "Offer accepted",
  no_offer: "No offer",
  withdrawn: "Withdrawn",
};

export const APPLICANT_STATUS_TEXT: Record<ApplicationStatus, string> = {
  in_progress: "Draft in progress.",
  recollecting: "A reviewer needs more information. Update your details and submit again.",
  manual_review: "Submitted for review. No decision has been made.",
  approved_for_offer: "A reviewer approved this application. Offers are not part of this demo yet.",
  rejected: "A reviewer closed this application.",
  offer_ready: "An offer is ready.",
  offer_accepted: "Offer accepted.",
  no_offer: "No offer is available.",
  withdrawn: "This application was withdrawn.",
};

export const SCENARIOS: { letter: string; name: string; result: string }[] = [
  { letter: "C", name: "Clean", result: "Everything verifies; goes to a reviewer as a pass" },
  { letter: "N", name: "Name mismatch", result: "Name differs from the PAN; reviewer flag" },
  { letter: "L", name: "Low bureau score", result: "Recommended rejection" },
  { letter: "M", name: "Income mismatch", result: "Bank income is lower; reviewer flag" },
  { letter: "S", name: "Spoof signal", result: "Recommended rejection (fraud)" },
  { letter: "T", name: "Thin file", result: "No bureau record; reviewer flag" },
  { letter: "G", name: "Location mismatch", result: "Reviewer flag" },
  { letter: "D", name: "Risky device", result: "Reviewer flag" },
  { letter: "B", name: "Blocked device", result: "Recommended rejection (fraud)" },
  { letter: "F", name: "Face mismatch", result: "Recommended rejection (KYC failed)" },
  {
    letter: "R",
    name: "Inconclusive face match",
    result: "You are asked to redo the identity step",
  },
];
