/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type ApplicationId = string;
export type CanSubmit = boolean;
export type CreatedAt = string;
export type EmploymentType = "salaried" | "self_employed" | "retired" | "unemployed" | "student";
export type FullName = string | null;
export type LoanPurpose = string | null;
export type MonthlyIncome = string | null;
export type RequestedAmount = string | null;
export type RequestedTenureMonths = number | null;
export type AadhaarMasked = string;
export type DateOfBirth = string;
export type PanMasked = string;
export type Provider = string;
export type Region = string;
export type MissingRequiredFields = string[];
export type Notice = string;
export type Provenance = "applicant_claim";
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
export type UpdatedAt = string;
export type ConsentStatus = "granted" | "denied" | "unclear" | "not_captured";
export type LivenessStatus = "passed" | "failed" | "pending";
export type MissingSteps = ("consent" | "liveness" | "identity")[];

export interface ApplicationView {
  application_id: ApplicationId;
  can_submit: CanSubmit;
  created_at: CreatedAt;
  fields: ApplicationFields;
  identity: IdentitySummary | null;
  missing_required_fields: MissingRequiredFields;
  notice: Notice;
  provenance: Provenance;
  status: ApplicationStatus;
  updated_at: UpdatedAt;
  verification: VerificationSummary;
}
export interface ApplicationFields {
  employment_type: EmploymentType | null;
  full_name: FullName;
  loan_purpose: LoanPurpose;
  monthly_income: MonthlyIncome;
  requested_amount: RequestedAmount;
  requested_tenure_months: RequestedTenureMonths;
}
export interface IdentitySummary {
  aadhaar_masked: AadhaarMasked;
  date_of_birth: DateOfBirth;
  pan_masked: PanMasked;
  provider: Provider;
  region: Region;
}
export interface VerificationSummary {
  consent_status: ConsentStatus | null;
  liveness_status: LivenessStatus | null;
  missing_steps: MissingSteps;
}
