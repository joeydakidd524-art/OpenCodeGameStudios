import {
  createHash,
  createPrivateKey,
  createPublicKey,
  randomUUID,
  sign,
  verify,
  type KeyObject,
} from 'node:crypto';
import { appendFileSync } from 'node:fs';
import { canonicalJson } from './canonical.ts';
import type { KeyLike } from './token.ts';

export type ReceiptDecision = 'allowed' | 'approved_by_human' | 'denied';

export interface ReceiptBody {
  v: 1;
  receipt_id: string;
  agent: string;
  token_nonce: string;
  merchant: string;
  resource: string;
  amount: number;
  asset: string;
  rail: string;
  settlement_ref: string | null;
  policy_decision: ReceiptDecision;
  denied_reason?: string;
  issued_at: number;
}

export interface ReceiptEntry {
  body: ReceiptBody;
  prev_hash: string;
  hash: string;
  signature: string;
}

export interface ReceiptInput {
  agent: string;
  token_nonce: string;
  merchant: string;
  resource: string;
  amount: number;
  asset: string;
  rail: string;
  settlement_ref: string | null;
  policy_decision: ReceiptDecision;
  denied_reason?: string;
  issued_at?: number;
}

export const GENESIS_HASH = 'genesis';

function toPrivateKey(key: KeyLike): KeyObject {
  return typeof key === 'string' ? createPrivateKey(key) : key;
}

function toPublicKey(key: KeyLike): KeyObject {
  return typeof key === 'string' ? createPublicKey(key) : key;
}

function signingPayload(body: ReceiptBody, prevHash: string): string {
  return canonicalJson({ body, prev_hash: prevHash });
}

export function receiptHash(body: ReceiptBody, prevHash: string): string {
  return createHash('sha256').update(signingPayload(body, prevHash), 'utf8').digest('hex');
}

/**
 * Append-only, hash-chained, Ed25519-signed receipt log. Pass a file path to
 * mirror each entry to disk as JSONL (mode 0600); omit it for in-memory use.
 */
export class ReceiptLog {
  privateKey: KeyObject;
  filePath?: string;
  entries: ReceiptEntry[] = [];
  prevHash = GENESIS_HASH;

  constructor(privateKey: KeyLike, filePath?: string) {
    this.privateKey = toPrivateKey(privateKey);
    this.filePath = filePath;
  }

  append(input: ReceiptInput): ReceiptEntry {
    const body: ReceiptBody = {
      v: 1,
      receipt_id: randomUUID(),
      agent: input.agent,
      token_nonce: input.token_nonce,
      merchant: input.merchant,
      resource: input.resource,
      amount: input.amount,
      asset: input.asset,
      rail: input.rail,
      settlement_ref: input.settlement_ref,
      policy_decision: input.policy_decision,
      ...(input.denied_reason !== undefined ? { denied_reason: input.denied_reason } : {}),
      issued_at: input.issued_at ?? Math.floor(Date.now() / 1000),
    };
    const prevHash = this.prevHash;
    const payload = signingPayload(body, prevHash);
    const hash = createHash('sha256').update(payload, 'utf8').digest('hex');
    const signature = sign(null, Buffer.from(payload, 'utf8'), this.privateKey).toString('base64url');
    const entry: ReceiptEntry = { body, prev_hash: prevHash, hash, signature };
    this.entries.push(entry);
    this.prevHash = hash;
    if (this.filePath) {
      appendFileSync(this.filePath, `${JSON.stringify(entry)}\n`, { mode: 0o600 });
    }
    return entry;
  }
}

export function verifyReceiptLog(
  entries: ReceiptEntry[],
  publicKey: KeyLike,
): { ok: boolean; errors: string[] } {
  const errors: string[] = [];
  const key = toPublicKey(publicKey);
  let expectedPrev = GENESIS_HASH;
  entries.forEach((entry, index) => {
    if (!entry || typeof entry !== 'object' || !entry.body) {
      errors.push(`entry ${index}: malformed entry`);
      return;
    }
    if (entry.prev_hash !== expectedPrev) {
      errors.push(`entry ${index}: prev_hash does not match previous entry`);
    }
    const payload = signingPayload(entry.body, entry.prev_hash);
    const expectedHash = createHash('sha256').update(payload, 'utf8').digest('hex');
    if (entry.hash !== expectedHash) {
      errors.push(`entry ${index}: hash mismatch`);
    }
    let valid = false;
    try {
      valid = verify(
        null,
        Buffer.from(payload, 'utf8'),
        key,
        Buffer.from(entry.signature, 'base64url'),
      );
    } catch {
      valid = false;
    }
    if (!valid) {
      errors.push(`entry ${index}: signature invalid`);
    }
    expectedPrev = entry.hash;
  });
  return { ok: errors.length === 0, errors };
}
