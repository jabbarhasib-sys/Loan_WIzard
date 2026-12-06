/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type ChallengeId = string;
export type ExpiresAt = string;
export type Notice = string;
export type LivenessStep = "turn_head_left" | "turn_head_right" | "blink_twice" | "smile";
export type Steps = LivenessStep[];

export interface LivenessChallengeView {
  challenge_id: ChallengeId;
  expires_at: ExpiresAt;
  notice: Notice;
  steps: Steps;
}
