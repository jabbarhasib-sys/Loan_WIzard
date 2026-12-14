"use client";

import { useEffect, useState } from "react";

import { ApiRequestError, api, toApiRequestError } from "@/lib/api";
import type { ConsentOutcome } from "@/lib/generated/ConsentOutcome";
import type { ConsentScript } from "@/lib/generated/ConsentScript";
import type { Language } from "@/lib/generated/ConsentSubmission";
import { LANGUAGE_LABELS, LANGUAGE_OPTIONS } from "@/lib/labels";
import { listenOnce, speechSupported } from "@/lib/speech";

import { ErrorSummary } from "./ErrorSummary";

interface Props {
  applicationId: string;
  alreadyGranted: boolean;
  onChanged: () => void;
}

const SPEECH_ERRORS: Record<string, string> = {
  "not-allowed": "Microphone access was blocked. Type your answer instead.",
  "no-speech": "We did not hear anything. Try again, or type your answer.",
  "audio-capture": "No microphone was found. Type your answer instead.",
};

export function ConsentStep({ applicationId, alreadyGranted, onChanged }: Props) {
  const [language, setLanguage] = useState<Language>("en");
  const [script, setScript] = useState<ConsentScript | null>(null);
  const [answer, setAnswer] = useState("");
  const [outcome, setOutcome] = useState<ConsentOutcome | null>(null);
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [hint, setHint] = useState<string | null>(null);
  const [error, setError] = useState<ApiRequestError | null>(null);
  const [canSpeak, setCanSpeak] = useState(false);

  useEffect(() => setCanSpeak(speechSupported()), []);

  useEffect(() => {
    let cancelled = false;
    api
      .getConsentScript(applicationId, language)
      .then((loaded) => !cancelled && setScript(loaded))
      .catch((caught: unknown) => !cancelled && setError(toApiRequestError(caught)));
    return () => {
      cancelled = true;
    };
  }, [applicationId, language]);

  const granted = alreadyGranted || outcome?.status === "granted";
  const closed = granted || outcome?.status === "denied" || outcome?.needs_manual_review === true;

  async function send(body: Parameters<typeof api.submitConsent>[1]) {
    setBusy(true);
    setError(null);
    setHint(null);
    try {
      const result = await api.submitConsent(applicationId, body);
      setOutcome(result);
      setAnswer("");
      onChanged();
    } catch (caught) {
      setError(toApiRequestError(caught));
    } finally {
      setBusy(false);
    }
  }

  async function speak() {
    setHint(null);
    setListening(true);
    try {
      const heard = await listenOnce(language);
      await send({
        language,
        transcript: heard.transcript.slice(0, 200),
        input_mode: "voice",
        asr_confidence: heard.confidence,
      });
    } catch (caught) {
      const code = caught instanceof Error ? caught.message : "";
      setHint(SPEECH_ERRORS[code] ?? "We could not use the microphone. Type your answer instead.");
    } finally {
      setListening(false);
    }
  }

  if (granted) {
    return (
      <div className="alert alert-success" role="status">
        <p>Consent recorded.</p>
      </div>
    );
  }

  return (
    <div>
      <div className="field">
        <label htmlFor="consent-language">Language</label>
        <select
          id="consent-language"
          value={language}
          onChange={(e) => setLanguage(e.target.value as Language)}
          disabled={busy || closed}
        >
          {LANGUAGE_OPTIONS.map((option) => (
            <option key={option} value={option}>
              {LANGUAGE_LABELS[option]}
            </option>
          ))}
        </select>
      </div>

      <blockquote className="script" lang={language === "hi-en" ? "en" : language}>
        {script?.prompt_text ?? "Loading…"}
      </blockquote>

      {error && <ErrorSummary error={error} />}
      {outcome && (
        <div
          className={`alert ${outcome.status === "denied" ? "alert-error" : "alert-warning"}`}
          role="status"
        >
          <p>{outcome.message}</p>
          {outcome.attempts_remaining > 0 && (
            <p>
              {outcome.attempts_remaining} {outcome.attempts_remaining === 1 ? "try" : "tries"}{" "}
              left.
            </p>
          )}
        </div>
      )}
      {hint && (
        <p className="hint" role="status">
          {hint}
        </p>
      )}

      {!closed && (
        <>
          {canSpeak && (
            <div className="field">
              <button type="button" className="button" onClick={speak} disabled={busy || listening}>
                {listening ? "Listening…" : "Speak your answer"}
              </button>
              <p className="hint">
                Your browser may send the audio to its speech service to turn it into text. You can
                type instead.
              </p>
            </div>
          )}
          <div className="field">
            <label htmlFor="consent-answer">
              {canSpeak ? "Or type your answer" : "Your answer"}
            </label>
            <div className="inline">
              <input
                id="consent-answer"
                value={answer}
                maxLength={200}
                autoComplete="off"
                onChange={(e) => setAnswer(e.target.value)}
              />
              <button
                type="button"
                className="button button-quiet"
                disabled={busy || answer.trim() === ""}
                onClick={() => send({ language, transcript: answer, input_mode: "text" })}
              >
                Send answer
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
