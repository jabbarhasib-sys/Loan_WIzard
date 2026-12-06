/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type ApplicantName = string | null;
export type ApplicationId = string;
export type CaseId = string;
export type DecidedAt = string | null;
export type NonOverridableReasonCodes = string[];
export type OpenedAt = string;
export type ReasonCodes = string[];
export type Outcome = "pass" | "manual_review" | "retry_pricing" | "recollect" | "reject";
export type ApplicationStatus =
  | "in_progress"
  | "recollecting"
  | "manual_review"
  | "offer_ready"
  | "offer_accepted"
  | "rejected"
  | "approved_for_offer"
  | "no_offer"
  | "withdrawn";
export type Cases = CaseSummary[];

export interface CaseList {
  cases: Cases;
}
export interface CaseSummary {
  applicant_name: ApplicantName;
  application_id: ApplicationId;
  case_id: CaseId;
  decided_at: DecidedAt;
  non_overridable_reason_codes: NonOverridableReasonCodes;
  opened_at: OpenedAt;
  reason_codes: ReasonCodes;
  recommendation: Outcome | null;
  status: ApplicationStatus;
}
