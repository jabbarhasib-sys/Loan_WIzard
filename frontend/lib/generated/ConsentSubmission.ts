/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type AsrConfidence = number | null;
export type InputMode = "voice" | "text";
export type Language = "en" | "hi" | "kn" | "hi-en";
export type Transcript = string;

export interface ConsentSubmission {
  asr_confidence?: AsrConfidence;
  input_mode: InputMode;
  language: Language;
  transcript: Transcript;
}
