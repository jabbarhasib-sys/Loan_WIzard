/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type EmploymentType = "salaried" | "self_employed" | "retired" | "unemployed" | "student";
export type FullName = string | null;
export type LoanPurpose = string | null;
export type MonthlyIncome = number | string | null;
export type RequestedAmount = number | string | null;
export type RequestedTenureMonths = number | null;

/**
 * Partial update. Omitted fields are untouched; an explicit ``null`` clears one.
 */
export interface ApplicationFieldsUpdate {
  employment_type?: EmploymentType | null;
  full_name?: FullName;
  loan_purpose?: LoanPurpose;
  monthly_income?: MonthlyIncome;
  requested_amount?: RequestedAmount;
  requested_tenure_months?: RequestedTenureMonths;
}
