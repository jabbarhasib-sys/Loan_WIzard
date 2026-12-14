import type { ApiError } from "./generated/ApiError";
import type { ApplicationFieldsUpdate } from "./generated/ApplicationFieldsUpdate";
import type { ApplicationView } from "./generated/ApplicationView";
import type { CaseDetail } from "./generated/CaseDetail";
import type { CaseList } from "./generated/CaseList";
import type { ConsentOutcome } from "./generated/ConsentOutcome";
import type { ConsentScript } from "./generated/ConsentScript";
import type { ConsentSubmission, Language } from "./generated/ConsentSubmission";
import type { DecisionRequest } from "./generated/DecisionRequest";
import type { IdentitySubmission } from "./generated/IdentitySubmission";
import type { LivenessChallengeView } from "./generated/LivenessChallengeView";
import type { LivenessOutcome } from "./generated/LivenessOutcome";
import type { LivenessSubmission } from "./generated/LivenessSubmission";
import type { QueueFilter } from "./status";
import type { SubmitRequest } from "./generated/SubmitRequest";
import type { SubmitResponse } from "./generated/SubmitResponse";
import type { VideoSessionView } from "./generated/VideoSessionView";

/** Every failure the UI can show, normalised to the backend's error envelope. */
export class ApiRequestError extends Error {
  constructor(
    readonly status: number,
    readonly error: ApiError,
  ) {
    super(error.message);
  }

  /** Field name -> first message, for rendering next to inputs. */
  get fieldMessages(): Record<string, string> {
    const messages: Record<string, string> = {};
    for (const item of this.error.field_errors ?? []) {
      if (item.field && !(item.field in messages)) messages[item.field] = item.message;
    }
    return messages;
  }
}

/** Normalise any caught value so UI error handlers never crash on non-API exceptions. */
export function toApiRequestError(caught: unknown): ApiRequestError {
  if (caught instanceof ApiRequestError) return caught;
  return new ApiRequestError(0, {
    code: "unexpected_error",
    message:
      caught instanceof Error && caught.message
        ? caught.message
        : "Something went wrong on our side. Try again in a moment.",
    field_errors: [],
  });
}

function isApiError(body: unknown): body is ApiError {
  return (
    typeof body === "object" &&
    body !== null &&
    typeof (body as ApiError).code === "string" &&
    typeof (body as ApiError).message === "string"
  );
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...init,
      cache: "no-store",
      headers: { "Content-Type": "application/json", ...init.headers },
    });
  } catch {
    throw new ApiRequestError(0, {
      code: "network_error",
      message: "Cannot reach the server. Check your connection and try again.",
      field_errors: [],
    });
  }

  if (response.ok) return (await response.json()) as T;

  const body: unknown = await response.json().catch(() => null);
  throw new ApiRequestError(
    response.status,
    isApiError(body)
      ? body
      : {
          code: "unexpected_error",
          message: "Something went wrong on our side. Try again in a moment.",
          field_errors: [],
        },
  );
}

export const api = {
  startApplication: (idempotencyKey: string) =>
    request<ApplicationView>("/applications", {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
    }),

  getApplication: (id: string) => request<ApplicationView>(`/applications/${id}`),

  updateApplication: (id: string, body: ApplicationFieldsUpdate) =>
    request<ApplicationView>(`/applications/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  submitApplication: (id: string, body: SubmitRequest) =>
    request<SubmitResponse>(`/applications/${id}/submit`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  submitIdentity: (id: string, body: IdentitySubmission) =>
    request<ApplicationView>(`/applications/${id}/identity`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),

  getConsentScript: (id: string, language: Language) =>
    request<ConsentScript>(`/applications/${id}/consent/script?language=${language}`),

  submitConsent: (id: string, body: ConsentSubmission) =>
    request<ConsentOutcome>(`/applications/${id}/consent`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  startVideoSession: (id: string) =>
    request<VideoSessionView>(`/applications/${id}/video-session`, { method: "POST" }),

  issueLivenessChallenge: (id: string) =>
    request<LivenessChallengeView>(`/applications/${id}/liveness/challenge`, { method: "POST" }),

  submitLiveness: (id: string, body: LivenessSubmission) =>
    request<LivenessOutcome>(`/applications/${id}/liveness/result`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

const adminHeaders = (token: string) => ({ "X-Admin-Token": token });

/** Reviewer endpoints. The token is held in memory by the caller and sent per request. */
export const adminApi = {
  listCases: (token: string, status: QueueFilter) =>
    request<CaseList>(`/admin/cases?status=${status}`, { headers: adminHeaders(token) }),

  getCase: (token: string, caseId: string) =>
    request<CaseDetail>(`/admin/cases/${caseId}`, { headers: adminHeaders(token) }),

  decide: (token: string, caseId: string, body: DecisionRequest) =>
    request<CaseDetail>(`/admin/cases/${caseId}/decision`, {
      method: "POST",
      headers: adminHeaders(token),
      body: JSON.stringify(body),
    }),
};
