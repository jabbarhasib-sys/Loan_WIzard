/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */

export type ApplicationId = string;
export type Outcome = "pass" | "manual_review" | "retry_pricing" | "recollect" | "reject";
export type ApplicationId1 = string;
export type CreatedAt = string;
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
export type IdempotencyKey = string;
export type InputSnapshotHash = string;
export type LangfuseTraceId = string | null;
export type LoopCount = number;
export type OverrideReason = string | null;
export type ReasonCodes = string[];
export type ReviewerId = string | null;
export type BureauMockSnapshotId = string | null;
export type ConsentScriptVersion = string | null;
export type ExtractionSchemaVersion = string | null;
export type LlmModelId = string | null;
export type ModelVersion = string | null;
export type PricingVersion = string | null;
export type PromptVersion = string | null;
export type RiskBandThresholdsVersion = string | null;
export type RulesVersion = string | null;
export type AuditLog = AuditRecord[];
export type CanApprove = boolean;
export type CaseId = string;
export type Claimed = string | null;
export type Field = string;
export type Label = string;
export type Match = "match" | "mismatch" | "unverified";
export type Verified = string | null;
export type Comparison = ComparisonRow[];
export type InputSnapshotHash1 = string;
export type NonOverridableReasonCodes = string[];
export type Notice = string;
export type Name = string;
export type Provider = "simulated";
export type Version = string;
export type Providers = ProviderResultView[];
export type ReasonCodes1 = string[];
export type ApplicationId2 = string;
export type CaseId1 = string;
export type DecidedAt = string | null;
export type ReviewDecision = "approve" | "reject" | "recollect";
export type NonOverridableReasonCodes1 = string[];
export type OverrideReason1 = string | null;
export type ReasonCodes2 = string[];
export type ReviewerId1 = string | null;
export type ReviewStatus = "pending" | "decided";
export type Description = string;
export type MissingFields = string[];
export type ReasonCode = string | null;
export type RuleId = string;
/**
 * What a failed rule demands of the workflow.
 *
 * HARD       stop; the application cannot proceed (rejection / fraud block)
 * RECOLLECT  required data or evidence is missing or unusable; ask again
 * RESIZE     affordability breach; re-run pricing with a smaller/longer offer
 * REVIEW     a human officer must look at the case
 * SOFT       informational; recorded on the timeline, never blocks
 */
export type Severity = "hard" | "recollect" | "resize" | "review" | "soft";
export type RuleStatus = "passed" | "failed" | "missing_data";
export type Rules = RuleOutcomeView[];
export type At = string;
export type Component = string;
export type Event = string;
export type ReasonCodes3 = string[];
export type Timeline = TimelineEvent[];

export interface CaseDetail {
  application_id: ApplicationId;
  audit_log: AuditLog;
  can_approve: CanApprove;
  case_id: CaseId;
  comparison: Comparison;
  input_snapshot_hash: InputSnapshotHash1;
  non_overridable_reason_codes: NonOverridableReasonCodes;
  notice: Notice;
  providers: Providers;
  reason_codes: ReasonCodes1;
  recommendation: Outcome | null;
  review: ManualReviewCase;
  rules: Rules;
  status: ApplicationStatus;
  timeline: Timeline;
  versions: VersionManifest;
}
/**
 * Immutable decision record; enough to replay the decision bit for bit.
 */
export interface AuditRecord {
  affordability_outcome?: Outcome | null;
  application_id: ApplicationId1;
  created_at: CreatedAt;
  eligibility_outcome?: Outcome | null;
  final_status: ApplicationStatus;
  idempotency_key: IdempotencyKey;
  input_snapshot_hash: InputSnapshotHash;
  langfuse_trace_id?: LangfuseTraceId;
  loop_count: LoopCount;
  override_reason?: OverrideReason;
  reason_codes?: ReasonCodes;
  reviewer_id?: ReviewerId;
  versions: VersionManifest;
}
/**
 * Everything needed to replay a decision. ``None`` = that stage never ran.
 */
export interface VersionManifest {
  bureau_mock_snapshot_id: BureauMockSnapshotId;
  consent_script_version: ConsentScriptVersion;
  extraction_schema_version: ExtractionSchemaVersion;
  kyc_tool_versions: KycToolVersions;
  llm_model_id: LlmModelId;
  model_version: ModelVersion;
  pricing_version: PricingVersion;
  prompt_version: PromptVersion;
  risk_band_thresholds_version: RiskBandThresholdsVersion;
  rules_version: RulesVersion;
}
export interface KycToolVersions {
  [k: string]: string;
}
export interface ComparisonRow {
  claimed: Claimed;
  field: Field;
  label: Label;
  match: Match;
  verified: Verified;
}
/**
 * One check's outcome, safe to show a reviewer. Strings only, never ID numbers.
 */
export interface ProviderResultView {
  name: Name;
  provider: Provider;
  summary: Summary;
  version: Version;
}
export interface Summary {
  [k: string]: string;
}
/**
 * A case paused at the human-review interrupt.
 *
 * The invariants below are the "no loophole" rule: a reviewer can never approve
 * a case carrying a non-overridable failure (consent, KYC, liveness, hard
 * eligibility, fraud), and every approval carries a written reason.
 */
export interface ManualReviewCase {
  application_id: ApplicationId2;
  case_id: CaseId1;
  decided_at?: DecidedAt;
  decision?: ReviewDecision | null;
  non_overridable_reason_codes?: NonOverridableReasonCodes1;
  override_reason?: OverrideReason1;
  reason_codes: ReasonCodes2;
  reviewer_id?: ReviewerId1;
  status?: ReviewStatus;
}
export interface RuleOutcomeView {
  description: Description;
  missing_fields: MissingFields;
  reason_code: ReasonCode;
  rule_id: RuleId;
  severity: Severity | null;
  status: RuleStatus;
}
export interface TimelineEvent {
  at: At;
  component: Component;
  event: Event;
  reason_codes: ReasonCodes3;
}
