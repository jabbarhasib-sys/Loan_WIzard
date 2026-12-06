/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type Language = "en" | "hi" | "kn" | "hi-en";
export type MaxAttempts = number;
export type PromptText = string;
export type ScriptVersion = string;

export interface ConsentScript {
  language: Language;
  max_attempts: MaxAttempts;
  prompt_text: PromptText;
  script_version: ScriptVersion;
}
