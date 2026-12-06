/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type ApplicationId = string;
export type DecisionMade = false;
export type Message = string;
export type NextSteps = string[];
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

export interface SubmitResponse {
  application_id: ApplicationId;
  decision_made: DecisionMade;
  message: Message;
  next_steps: NextSteps;
  status: ApplicationStatus;
}
