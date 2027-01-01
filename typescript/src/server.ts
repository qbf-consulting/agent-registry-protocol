import http from "node:http";
import { createHash, randomUUID } from "node:crypto";
import { evaluateAuthorityContract, InvalidAuthorityInput } from "./authority-contract.js";
import { evaluateAuthority } from "./authority.js";
import { createA2APublicationProjection } from "./a2a.js";
import { MemoryStore, CoreRecordConflict } from "./store.js";
import type { AuthorityEvaluationInput } from "./types.js";

const now = () => new Date().toISOString();
// Serialize parsed JSON recursively. A stringify replacer array is a global
// property allowlist, not a recursive key sort, and drops nested evidence.
// This is not a complete RFC 8785 input validator or proof profile.
function canonicalJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
  if (value !== null && typeof value === "object") {
    const record = value as Record<string, unknown>;
    return `{${Object.keys(record).sort().map(key => `${JSON.stringify(key)}:${canonicalJson(record[key])}`).join(",")}}`;
  }
  if (typeof value === "number" && !Number.isFinite(value)) {
    throw new TypeError("Cannot digest a non-finite JSON number");
  }
  const encoded = JSON.stringify(value);
  if (encoded === undefined) throw new TypeError("Cannot digest a non-JSON value");
  return encoded;
}
const digest = (value: unknown) => `sha256:${createHash("sha256").update(canonicalJson(value)).digest("hex")}`;

class InvalidJsonError extends Error {
  constructor() {
    super("invalid JSON request body");
    this.name = "InvalidJsonError";
  }
}

export interface ServerOptions { port?: number; host?: string; store?: MemoryStore; }

export function createArpaServer(options: ServerOptions = {}) {
  const store = options.store ?? new MemoryStore();
  const server = http.createServer(async (req: any, res: any) => {
    const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "127.0.0.1"}`);
    const send = (status: number, body: unknown) => {
      res.writeHead(status, { "content-type": "application/json" });
      res.end(JSON.stringify(body));
    };
    const problem = (status: number, code: string, title: string, detail = "") => send(status, {
      type: `https://arpa.example/problems/${code.toLowerCase()}`,
      title,
      status,
      code,
      detail,
      correlation_id: randomUUID(),
      reason_codes: [],
      retryable: false
    });
    const rawBody = async () => {
      const chunks: any[] = [];
      for await (const chunk of req) chunks.push(chunk);
      return Buffer.concat(chunks);
    };
    const body = async (): Promise<Record<string, unknown>> => {
      const raw = await rawBody();
      try {
        return JSON.parse(raw.toString("utf8") || "{}");
      } catch {
        throw new InvalidJsonError();
      }
    };
    const emit = (subject: string, eventType: string, payload: Record<string, unknown>) => store.addEvent({ event_id: randomUUID(), event_type: eventType, subject, effective_at: now(), issued_at: now(), payload });

    try {
      if (req.method === "GET" && url.pathname === "/health") return send(200, { status: "ok", version: "0.9.5-dev", implementation: "typescript" });
      if (req.method === "GET" && url.pathname === "/registry") return send(200, {
        registry_id: "registry:typescript", name: "ARPA TypeScript Registry", arpa_version: "0.9.0", implementation_release: "0.9.5-dev",
        supported_modules: ["ARPA-Core", "ARPA-Relations", "ARPA-Authority", "ARPA-Evidence"], supported_profiles: ["A", "C"],
        authoritative_base_uri: `http://${options.host ?? "127.0.0.1"}:${options.port ?? 8081}`, conformance_declaration_uri: "urn:arpa:typescript:conformance",
        event_retention_seconds: 86400, status_max_age_seconds: 300
      });

      if (req.method === "POST" && (url.pathname === "/agents" || url.pathname === "/records")) {
        const record = await body();
        if (url.pathname === "/agents" || record.record_type === "agent_core") {
          const aid = record.agent_id ?? record.subject;
          if (record.record_type !== "agent_core" || typeof aid !== "string" || !aid.startsWith("agentreg:") ||
              ("agent_id" in record && record.agent_id !== aid) || ("subject" in record && record.subject !== aid) ||
              typeof record.record_id !== "string" || !record.record_id)
            return problem(422, "ARPA-ID-INVALID", "Invalid agent core identifier");
          store.putRecord(record); emit(aid, "agent.registered", { record_id: record.record_id }); return send(201, record);
        }
        store.putRecord(record);
        const subject = record.agent_id ?? record.subject ?? record.record_id;
        emit(typeof subject === "string" ? subject : JSON.stringify(subject), "agent.metadata.updated", { record_id: record.record_id, record_type: record.record_type });
        return send(201, record);
      }
      if (req.method === "GET" && url.pathname === "/agents") {
        const cores = store.allRecords().filter((r) => r.record_type === "agent_core");
        const items = cores.flatMap((core) => {
          const aid = String(core.agent_id ?? core.subject ?? "");
          const refs = store.recordsForSubject(aid).filter((r) => r.record_type === "agent-description-reference" && (r.disclosure_class ?? "public") === "public");
          if (!refs.length) return [];
          return [createA2APublicationProjection(core as any, refs[refs.length - 1] as any)];
        });
        return send(200, { items, next_cursor: null });
      }
      const agentMatch = /^\/agents\/(.+)$/.exec(url.pathname);
      if (req.method === "GET" && agentMatch && !url.pathname.includes("/historical-resolution") && !url.pathname.includes("/events") && !url.pathname.includes("/status")) {
        const aid = decodeURIComponent(agentMatch[1]!); const records = store.recordsForSubject(aid, url.searchParams.get("at") ?? undefined);
        const core = records.filter((r) => r.record_type === "agent_core");
        if (!core.length) return problem(404, "ARPA-ID-NOT-FOUND", "Agent not found");
        return send(200, { agent: core[core.length - 1], records, resolution_time: now(), at: url.searchParams.get("at"), authoritativeness: "authoritative", projection_lag_seconds: 0 });
      }
      const histMatch = /^\/agents\/(.+)\/historical-resolution$/.exec(url.pathname);
      if (req.method === "GET" && histMatch) {
        const aid = decodeURIComponent(histMatch[1]!); const at = url.searchParams.get("at");
        if (url.searchParams.has("evidence_as_of") || url.searchParams.has("history_complete_through"))
          return problem(422, "ARPA-HISTORICAL-CUTOFF-UNSUPPORTED", "Historical evidence cutoff unsupported",
            "This reference service cannot select or attest history by recording-time cutoff");
        if (!at) return problem(422, "ARPA-HISTORICAL-TIME-REQUIRED", "Historical resolution requires at");
        const historical = store.recordsForSubject(aid, at); const current = store.recordsForSubject(aid);
        const hs = historical.filter((r) => r.record_type === "status").at(-1); const cs = current.filter((r) => r.record_type === "status").at(-1);
        if (!hs) return problem(409, "ARPA-HISTORICAL-EVIDENCE-UNAVAILABLE", "Historical status unavailable");
        if (!cs) return problem(409, "ARPA-AUTHORITY-INDETERMINATE", "Current status unavailable");
        const checkpoint = store.events(aid).at(-1)?.sequence ?? 0;
        return send(200, { subject: aid, requested_time: at, evaluation_time: now(), state_at_requested_time: hs, current_state: cs,
          reconstruction_status: "indeterminate", selected_records: historical.map((r) => ({ record_id: r.record_id ?? "unknown", version: String(r.schema_version ?? "1"), effective_from: r.effective_from ?? r.issued_at, effective_until: r.effective_until ?? null, digest: digest(r) })),
          event_checkpoint: `event:${checkpoint}`, later_material_events: [], historical_effect: "indeterminate", retention: { evidence_available: true, status: "indeterminate", boundary: null },
          evidence: { references: checkpoint ? [`event:${checkpoint}`] : [], integrity_status: "not_available", lineage_mechanism: null },
          warnings: ["History completeness, event coverage, integrity and retrospective effects are not verified; selected records are provisional."] });
      }
      if (req.method === "POST" && url.pathname === "/authority/evaluate/v1") {
        return send(200, evaluateAuthorityContract(await rawBody(), now()));
      }
      if (req.method === "POST" && url.pathname === "/authority/evaluate") {
        const payload = await body(); const result = evaluateAuthority(payload as unknown as AuthorityEvaluationInput);
        const receipt = { record_id: randomUUID(), record_type: "decision-receipt", schema_version: "1.0.0", issuer: "pdp:typescript", subject: String((payload.request as any)?.agent ?? "unknown"), issued_at: now(), effective_from: now(), effective_until: null, status: "issued", request_digest: digest(payload), decision: result.outcome, reason_codes: result.reasonCodes, evaluator: "pdp:typescript", policy_version: "typescript-0.3.0" };
        store.putRecord(receipt); return send(200, { decision: result.outcome, reason_codes: result.reasonCodes, decision_receipt: receipt });
      }
      if (req.method === "GET" && url.pathname === "/events") return send(200, { events: store.events(undefined, Number(url.searchParams.get("after") ?? 0)), after: Number(url.searchParams.get("after") ?? 0) });
      return problem(404, "ARPA-ID-NOT-FOUND", "Endpoint not found");
    } catch (error) {
      if (error instanceof CoreRecordConflict) {
        return problem(409, "ARPA-STATE-TRANSITION-INVALID", "Identifier already issued");
      }
      if (error instanceof InvalidAuthorityInput) {
        return problem(422, "ARPA-SCHEMA-INVALID", "Invalid reference authority input");
      }
      if (error instanceof InvalidJsonError) {
        return problem(400, "ARPA-INVALID-JSON", "Invalid JSON", "Request body must contain valid JSON.");
      }
      return problem(500, "ARPA-INTERNAL", "Internal error", "The server could not process the request.");
    }
  });
  return { server, store };
}

if (process.argv[1]?.endsWith("server.js")) {
  const port = Number(process.env.ARPA_TS_PORT ?? "8081");
  const host = process.env.ARPA_TS_HOST ?? "127.0.0.1";
  const { server } = createArpaServer({ port, host });
  server.listen(port, host, () => console.log(`ARPA TypeScript server listening on http://${host}:${port}`));
}
