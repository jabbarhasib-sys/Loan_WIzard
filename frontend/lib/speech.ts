import type { Language } from "./generated/ConsentSubmission";

// The browser's built-in recogniser (Chrome, Edge, Safari). TypeScript's DOM types do
// not include it, so only the parts used here are declared. Where it is missing the
// UI falls back to typing. Some browsers send the audio to their vendor's servers, so
// the UI says so before use; production should use a server-side speech service.
interface RecognitionResult {
  0: { transcript: string; confidence: number };
}
interface RecognitionEvent {
  results: ArrayLike<RecognitionResult>;
}
interface Recognition {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  abort(): void;
}
type RecognitionConstructor = new () => Recognition;

const LOCALES: Record<Language, string> = {
  en: "en-IN",
  hi: "hi-IN",
  kn: "kn-IN",
  "hi-en": "hi-IN",
};

function constructor(): RecognitionConstructor | undefined {
  const scope = window as unknown as {
    SpeechRecognition?: RecognitionConstructor;
    webkitSpeechRecognition?: RecognitionConstructor;
  };
  return scope.SpeechRecognition ?? scope.webkitSpeechRecognition;
}

export const speechSupported = (): boolean => constructor() !== undefined;

export interface Heard {
  transcript: string;
  confidence: number;
}

/** Listen for one short answer. Rejects with a short reason code on failure. */
export function listenOnce(language: Language): Promise<Heard> {
  return new Promise((resolve, reject) => {
    const Recognition = constructor();
    if (!Recognition) {
      reject(new Error("unsupported"));
      return;
    }
    const recognition = new Recognition();
    recognition.lang = LOCALES[language];
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    let settled = false;
    recognition.onresult = (event) => {
      settled = true;
      const best = event.results[0]?.[0];
      if (best) resolve({ transcript: best.transcript, confidence: best.confidence });
      else reject(new Error("no-speech"));
    };
    recognition.onerror = (event) => {
      settled = true;
      reject(new Error(event.error));
    };
    recognition.onend = () => {
      if (!settled) reject(new Error("no-speech"));
    };
    recognition.start();
  });
}
