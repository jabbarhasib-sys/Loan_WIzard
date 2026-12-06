// Generates lib/generated/*.ts from the JSON Schemas the backend exports to ../shared/schemas.
// Run after `make schemas`:  npm run gen:types
import { mkdir, writeFile } from "node:fs/promises";
import { compileFromFile } from "json-schema-to-typescript";

const CONTRACTS = [
  "ApplicationFieldsUpdate",
  "ApplicationView",
  "SubmitRequest",
  "SubmitResponse",
  "ApiError",
  "ConsentScript",
  "ConsentSubmission",
  "ConsentOutcome",
  "VideoSessionView",
  "LivenessChallengeView",
  "LivenessSubmission",
  "LivenessOutcome",
  "IdentitySubmission",
  "CaseList",
  "CaseDetail",
  "DecisionRequest",
];

await mkdir("lib/generated", { recursive: true });
for (const name of CONTRACTS) {
  const ts = await compileFromFile(`../shared/schemas/${name}.json`, {
    additionalProperties: false,
    bannerComment:
      "/* GENERATED from shared/schemas by `npm run gen:types`. Do not edit by hand. */",
  });
  await writeFile(`lib/generated/${name}.ts`, ts);
}
console.log(`generated ${CONTRACTS.length} contract types`);
