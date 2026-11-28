import test from "node:test";
import assert from "node:assert/strict";
import { once } from "node:events";
import { createHash } from "node:crypto";
import { createArpaServer } from "../src/server.js";
import { ArpaClient } from "../src/client.js";

// Expected bytes are explicit test data, not computed using the server serializer.
const sha256 = (bytes: string) => `sha256:${createHash("sha256").update(bytes).digest("hex")}`;

const actionBytes = '{"agent_status":{"observed_at":"2026-07-15T10:00:00Z","operation":"available","registration":"active","security":"normal","valid_until":"2026-07-15T10:05:00Z"},"authority_envelope":{"action_classes":["purchase.submit","purchase.read"],"effective_from":"2026-07-01T00:00:00Z","limits":{"per_transaction":100000},"resource_scope":["purchase:42","purchase:43"]},"profile":"C","request":{"action":"purchase.submit","amount":90000,"jurisdiction":null,"resource":"purchase:42","time":"2026-07-15T10:00:30Z"}}';

test("HTTP authority receipt digest covers the full evaluation payload", async () => {
  const { server } = createArpaServer({ port: 0, host: "127.0.0.1" });
  server.listen(0, "127.0.0.1"); await once(server, "listening");
  const address = server.address();
  assert.ok(address && typeof address === "object");
  const client = new ArpaClient(`http://127.0.0.1:${address.port}`);
  try {
    const cases = [
      { name: "valid", bytes: actionBytes, decision: "allow" },
      { name: "amount", bytes: actionBytes.replace('"amount":90000', '"amount":150000'), decision: "deny" },
      { name: "revocation", bytes: actionBytes.replace('"registration":"active"', '"registration":"revoked"'), decision: "deny" },
      { name: "stale", bytes: actionBytes.replace('"valid_until":"2026-07-15T10:05:00Z"', '"valid_until":"2026-07-15T10:00:01Z"'), decision: "indeterminate" },
      { name: "scope", bytes: actionBytes.replace('["purchase:42","purchase:43"]', '["purchase:43"]'), decision: "deny" },
      { name: "action", bytes: actionBytes.replace('"action":"purchase.submit"', '"action":"purchase.delete"'), decision: "deny" },
      { name: "array order", bytes: actionBytes.replace('["purchase.submit","purchase.read"]', '["purchase.read","purchase.submit"]'), decision: "allow" },
      // This extra request data is committed, not independently authorized by the evaluator.
      { name: "nested parameters", bytes: actionBytes.replace('"jurisdiction":null,"resource"', '"jurisdiction":null,"parameters":{"10":"ten","2":"two","items":[{"a":1,"b":2},null]},"resource"'), decision: "allow" },
    ];
    const observations = [];
    for (const c of cases) {
      const result = await client.evaluateAuthority(JSON.parse(c.bytes));
      observations.push({ name: c.name, decision: result.decision, digest: result.decision_receipt.request_digest });
    }
    const valid = JSON.parse(actionBytes);
    // Reverse the order at the top level and inside the request; preserve JSON values.
    const reordered = { request: Object.fromEntries(Object.entries(valid.request).reverse()), profile: valid.profile, authority_envelope: valid.authority_envelope, agent_status: valid.agent_status };
    const result = await client.evaluateAuthority(reordered);
    observations.push({ name: "object order", decision: result.decision, digest: result.decision_receipt.request_digest });
    assert.deepEqual(observations, [
      ...cases.map(c => ({ name: c.name, decision: c.decision, digest: sha256(c.bytes) })),
      { name: "object order", decision: "allow", digest: sha256(actionBytes) },
    ]);
    assert.equal(new Set(observations.slice(0, cases.length).map(o => o.digest)).size, cases.length);
  } finally { server.close(); }
});

const statusBytes = '{"agent_id":"agentreg:example:digest","assurance":"valid","authority":"valid","effective_at":"2026-07-15T10:00:00Z","effective_from":"2026-07-15T10:00:00Z","observed_at":"2026-07-15T10:00:00Z","operation":"available","proof":{"type":"test","value":"alpha"},"record_id":"status-digest","record_type":"status","registration":"active","security":"normal","source":"registry:example","valid_until":"2026-07-15T10:05:00Z"}';

test("historical HTTP selected-record digest covers nested evidence", async () => {
  const { server } = createArpaServer({ port: 0, host: "127.0.0.1" });
  server.listen(0, "127.0.0.1"); await once(server, "listening");
  const address = server.address();
  assert.ok(address && typeof address === "object");
  const client = new ArpaClient(`http://127.0.0.1:${address.port}`);
  try {
    // Isolated synthetic records exercise digest content only, not proof validity or update authority.
    const changed = statusBytes.replace('"value":"alpha"', '"value":"beta"');
    const observed = [];
    for (const bytes of [statusBytes, changed]) {
      await client.putRecord(JSON.parse(bytes));
      const result = await client.historicalResolution("agentreg:example:digest", "2026-07-15T10:00:30Z");
      assert.equal(result.selected_records.length, 1);
      assert.equal(result.selected_records[0].record_id, "status-digest");
      observed.push(result.selected_records[0].digest);
    }
    assert.deepEqual(observed, [sha256(statusBytes), sha256(changed)]);
    assert.notEqual(observed[0], observed[1]);
  } finally { server.close(); }
});

// JSON.parse can turn a syntactically valid exponent into a non-finite number.
// Such a value must not acquire a digest indistinguishable from JSON null.
test("HTTP authority evaluation does not emit a receipt for a non-finite number", async () => {
  const { server } = createArpaServer({ port: 0, host: "127.0.0.1" });
  server.listen(0, "127.0.0.1"); await once(server, "listening");
  const address = server.address();
  assert.ok(address && typeof address === "object");
  try {
    const response = await fetch(`http://127.0.0.1:${address.port}/authority/evaluate`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: actionBytes.replace('"amount":90000', '"amount":1e400')
    });
    const payload = await response.json();
    assert.equal(response.status, 500); // Existing bounded internal-error path.
    assert.equal(payload.code, "ARPA-INTERNAL");
    assert.equal(payload.decision_receipt, undefined);
  } finally { server.close(); }
});
