// Independent data-only consumer of the sandbox proof bytes; no Python imports.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
const [pack, trustPath] = process.argv.slice(2);
if (!pack || !trustPath) throw Error('usage: node scripts/verify_commitment_pack.mjs PACK OPERATOR_TRUST_JSON');
const read = name => {
  const raw = fs.readFileSync(path.join(pack, name + '.json'), 'utf8');
  const value = JSON.parse(raw);
  if (name !== 'manifest' && canonical(value) !== raw) throw Error('noncanonical or ambiguous JSON');
  return value;
};
const anchors = JSON.parse(fs.readFileSync(trustPath, 'utf8'));
function canonical(v) {
  if (v === null || typeof v === 'boolean') return JSON.stringify(v);
  if (typeof v === 'number' && Number.isSafeInteger(v)) return JSON.stringify(v);
  if (typeof v === 'string' && /^[\x00-\x7f]*$/.test(v)) return JSON.stringify(v);
  if (Array.isArray(v)) return '[' + v.map(canonical).join(',') + ']';
  if (typeof v === 'object') return '{' + Object.keys(v).sort().map(k=>canonical(k)+':'+canonical(v[k])).join(',') + '}';
  throw Error('unsupported canonical domain');
}
function require(value, reason) { if (!value) throw Error(reason); }
const hash = v => 'sha256:' + crypto.createHash('sha256').update(canonical(v)).digest('hex');
const manifest = read('manifest');
const now = manifest.time;
function verify(record, purpose, subject) {
  const p = record.proof, anchor = anchors[p.verification_method];
  require(canonical(Object.keys(p).sort()) === canonical(['created','expires','purpose','type','value','verification_method']), 'proof metadata');
  require(p.type === 'ARPA-Sandbox-Ed25519-v1' && p.purpose === purpose, 'proof context');
  require(canonical(record.subject) === canonical(subject), 'subject');
  require(anchor && anchor.issuer === record.issuer && anchor.purpose === purpose && canonical(anchor.subject) === canonical(subject), 'competence');
  const created = Date.parse(p.created)/1000, expires = Date.parse(p.expires)/1000;
  require(created <= now && now < expires && anchor.valid_from <= created && now < anchor.valid_until && anchor.revoked === false, 'validity/key status');
  const value = structuredClone(record); delete value.proof.value;
  const key = crypto.createPublicKey({key: Buffer.concat([Buffer.from('302a300506032b6570032100','hex'), Buffer.from(anchor.public_key,'base64')]), format:'der',type:'spki'});
  require(crypto.verify(null, Buffer.concat([Buffer.from('ARPA-SANDBOX-PROOF-v1\0'),Buffer.from(canonical(value))]), key, Buffer.from(p.value,'base64')), 'signature');
}
const a=read('action'), g=read('authority'), p=read('approval'), s=read('status'), d=read('decision'), e=read('execution'), effect=read('effect');
for (const [name, digest] of Object.entries(manifest.files)) require(hash(JSON.parse(fs.readFileSync(path.join(pack,name),'utf8')))===digest,'manifest digest '+name);
verify(g,'delegation_issuance',{principal:a.principal,agent:a.agent});
verify(p,'governance_decision',a.agent); verify(s,'security_suspension',g.record_id);
verify(d,'receipt_signing',a.agent); verify(e,'receipt_signing',a.agent);
require(p.request_digest===hash(a) && d.request_digest===hash(a) && e.input_digest===hash(a), 'action binding');
require(d.authority_digest===hash(g) && d.approval_digest===hash(p) && d.status_digest===hash(s), 'context');
require(d.decision==='allow' && !d.conditions.length && !d.evidence_scope, 'decision');
require(s.state==='active' && now-s.observed_at>=0 && now-s.observed_at<=120, 'status');
require(e.authority_decision_receipt===d.record_id && e.authority_envelope_id===g.record_id && e.task_id===a.task && e.policy_version===a.policy, 'receipt references');
require(hash(effect)===e.output_digest && hash(effect)===hash(a) && e.result==='success', 'effect binding');
console.log(JSON.stringify({signatures:5, exported_effect_binding:'verified', independently_observed_ledger:'not performed', operator_independence:'not established', institutional_competence:'not established'}));
