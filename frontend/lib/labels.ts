import type { EmploymentType } from "./generated/ApplicationView";
import type { Language } from "./generated/ConsentSubmission";
import type { LivenessStep } from "./generated/LivenessChallengeView";

// Record<EmploymentType, ...> makes the compiler flag a missing label whenever the
// backend enum gains a value and the types are regenerated.
export const EMPLOYMENT_LABELS: Record<EmploymentType, string> = {
  salaried: "Salaried",
  self_employed: "Self-employed",
  retired: "Retired",
  unemployed: "Unemployed",
  student: "Student",
};

export const EMPLOYMENT_OPTIONS = Object.keys(EMPLOYMENT_LABELS) as EmploymentType[];

export const FIELD_LABELS: Record<string, string> = {
  full_name: "Full name",
  employment_type: "Employment type",
  monthly_income: "Monthly income",
  requested_amount: "Loan amount",
  requested_tenure_months: "Repayment period",
  loan_purpose: "Loan purpose",
  consent: "Consent",
  liveness: "Liveness check",
  identity: "Identity details",
};

export const LANGUAGE_LABELS: Record<Language, string> = {
  en: "English",
  hi: "हिन्दी",
  kn: "ಕನ್ನಡ",
  "hi-en": "Hinglish",
};

export const LANGUAGE_OPTIONS = Object.keys(LANGUAGE_LABELS) as Language[];

export const LIVENESS_STEP_LABELS: Record<LivenessStep, string> = {
  turn_head_left: "Turn your head to the left",
  turn_head_right: "Turn your head to the right",
  blink_twice: "Blink twice",
  smile: "Smile",
};
