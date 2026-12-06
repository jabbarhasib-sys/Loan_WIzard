/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type Attempts = number;
export type AttemptsRemaining = number;
export type Message = string;
export type NeedsManualReview = boolean;
export type ConsentStatus = "granted" | "denied" | "unclear" | "not_captured";

export interface ConsentOutcome {
  attempts: Attempts;
  attempts_remaining: AttemptsRemaining;
  message: Message;
  needs_manual_review: NeedsManualReview;
  status: ConsentStatus;
}
