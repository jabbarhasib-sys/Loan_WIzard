/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type Attempts = number;
export type AttemptsRemaining = number;
export type Message = string;
export type NeedsManualReview = boolean;
export type Provider = "simulated";
export type LivenessStatus = "passed" | "failed" | "pending";

export interface LivenessOutcome {
  attempts: Attempts;
  attempts_remaining: AttemptsRemaining;
  message: Message;
  needs_manual_review: NeedsManualReview;
  provider: Provider;
  status: LivenessStatus;
}
