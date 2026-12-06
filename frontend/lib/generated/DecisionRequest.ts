/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type ReviewDecision = "approve" | "reject" | "recollect";
export type OverrideReason = string | null;
export type ReviewerId = string;

export interface DecisionRequest {
  decision: ReviewDecision;
  override_reason?: OverrideReason;
  reviewer_id: ReviewerId;
}
