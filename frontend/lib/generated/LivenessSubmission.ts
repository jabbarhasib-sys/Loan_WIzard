/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type ChallengeId = string;
export type LivenessStep = "turn_head_left" | "turn_head_right" | "blink_twice" | "smile";
export type CompletedSteps = LivenessStep[];

export interface LivenessSubmission {
  challenge_id: ChallengeId;
  completed_steps: CompletedSteps;
}
