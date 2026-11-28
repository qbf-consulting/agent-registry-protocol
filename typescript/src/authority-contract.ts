/** Versioned reference evidence. Supplied records have no verified provenance. */
import { createHash, randomUUID } from "node:crypto";
import { Ajv2020 } from "ajv/dist/2020.js";
import addFormatsModule from "ajv-formats";
import { evaluateAuthority } from "./authority.js";
import { assembleDecisionReceipt } from "./receipts.js";
import { readJson } from "./repository.js";
import type { AuthorityEvaluationInput } from "./types.js";

const ajv = new Ajv2020({ strict: false });
const addFormats = addFormatsModule as unknown as (value: typeof ajv) => void;
addFormats(ajv);
for (const name of ["common/envelope", "status", "authority-envelope", "reference-authority-input",
  "authority-evaluation-result", "decision-receipt"]) {
  ajv.addSchema(readJson<object>(`schemas/${name}.schema.json`), name);
}

export class InvalidAuthorityInput extends Error {}

export function canonicalAuthorityJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonicalAuthorityJson).join(",")}]`;
  if (value !== null && typeof value === "object") {
    const object = value as Record<string, unknown>;
    return `{${Object.keys(object).sort().map(key =>
      `${canonicalAuthorityJson(key)}:${canonicalAuthorityJson(object[key])}`).join(",")}}`;
  }
  if (typeof value === "number" && !Number.isSafeInteger(value)) {
    throw new InvalidAuthorityInput("Outside safe integer JSON subset");
  }
  if (typeof value === "string" && /[\uD800-\uDFFF]/u.test(value)) {
    throw new InvalidAuthorityInput("Expected Unicode scalar values");
  }
  const encoded = JSON.stringify(value);
  if (encoded === undefined) throw new InvalidAuthorityInput("Expected JSON value");
  return encoded;
}

export function authorityDigest(value: unknown): string {
  return `sha256:${createHash("sha256").update(canonicalAuthorityJson(value)).digest("hex")}`;
}

type CanonicalInput = AuthorityEvaluationInput & {
  request: AuthorityEvaluationInput["request"] & { agent: string };
  agent_status: (NonNullable<AuthorityEvaluationInput["agent_status"]> & { agent_id: string }) | null;
  authority_envelope: (NonNullable<AuthorityEvaluationInput["authority_envelope"]> & {
    subject: { agent: string; principal: string }; issuer: string;
  }) | null;
};

export function evaluateAuthorityContract(raw: Uint8Array, issuedAt: string) {
  let text: string;
  let parsed: unknown;
  try {
    text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(raw);
    parsed = JSON.parse(text);
  } catch {
    throw new InvalidAuthorityInput("Expected UTF-8 JSON");
  }
  let canonical: string;
  try {
    canonical = canonicalAuthorityJson(parsed);
  } catch (error) {
    if (error instanceof RangeError) throw new InvalidAuthorityInput("JSON nesting exceeds the parser limit");
    throw error;
  }
  if (text !== canonical || !ajv.validate("reference-authority-input", parsed)) {
    throw new InvalidAuthorityInput("Expected canonical reference authority input");
  }
  const input = parsed as CanonicalInput;
  const { request, agent_status: status, authority_envelope: envelope } = input;
  if ((status && status.agent_id !== request.agent) || (envelope && (envelope.subject.agent !== request.agent || envelope.subject.principal !== envelope.issuer))) {
    throw new InvalidAuthorityInput("Evidence subject does not match request agent");
  }
  const trace = { authorityRecords: [], conditions: [] };
  const decision = evaluateAuthority(input, trace);
  const policy = { id: "arpa:reference:bounded-authority", version: "1", applicable: decision.outcome !== "not_applicable" };
  const conditions = trace.conditions.length ? { conditions: trace.conditions } : {};
  const common = {
    decision: decision.outcome, reason_codes: decision.reasonCodes, evaluation_time: request.time, ...conditions
  };
  const issuer = "pdp:typescript";
  const receipt = policy.applicable ? {
    decision_receipt: assembleDecisionReceipt({
      record_id: randomUUID(), schema_version: "1.1.0",
      subject: request.agent, issued_at: issuedAt, status: "issued",
      request_digest: authorityDigest(request),
      evaluation_context_digest: authorityDigest({ input, policy }),
      evaluated_authority_records: trace.authorityRecords, evaluated_policy_version: policy.version,
      validity_duration_seconds: 0, evidence_scope: "unsigned_reference", evaluator_identity: issuer, evidence: [], governance: [],
      evaluated_status_records: [], ...common
    })
  } : {};
  const result = { ...common, policy, ...receipt };
  if (!ajv.validate("authority-evaluation-result", result)) throw new Error("Invalid generated authority result");
  return result;
}
