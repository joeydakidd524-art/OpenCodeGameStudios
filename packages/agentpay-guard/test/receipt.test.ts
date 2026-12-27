import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { ReceiptLog, verifyReceiptLog, type ReceiptInput } from '../src/receipt.ts';
import { generateKeyPair } from '../src/token.ts';

function input(overrides: Partial<ReceiptInput> = {}): ReceiptInput {
  return {
    agent: 'agent-1',
    token_nonce: 'nonce-1',
    merchant: 'demo-shop',
    resource: '/resource',
    amount: 5,
    asset: 'USDC',
    rail: 'mock',
    settlement_ref: 'mock:1',
    policy_decision: 'allowed',
    issued_at: 1000,
    ...overrides,
  };
}

test('appends a hash-chained, signed receipt log that verifies offline', () => {
  const keys = generateKeyPair();
  const log = new ReceiptLog(keys.privateKey);
  const first = log.append(input());
  const second = log.append(input({ settlement_ref: 'mock:2', issued_at: 1001 }));
  assert.equal(first.prev_hash, 'genesis');
  assert.equal(second.prev_hash, first.hash);
  assert.equal(log.entries.length, 2);
  const result = verifyReceiptLog(log.entries, keys.publicKey);
  assert.deepEqual(result, { ok: true, errors: [] });
});

test('detects tampered receipt bodies and broken chains', () => {
  const keys = generateKeyPair();
  const log = new ReceiptLog(keys.privateKey);
  log.append(input());
  log.append(input({ settlement_ref: 'mock:2' }));

  const tampered = structuredClone(log.entries);
  tampered[0].body.amount = 1;
  const tamperedResult = verifyReceiptLog(tampered, keys.publicKey);
  assert.equal(tamperedResult.ok, false);
  assert.ok(tamperedResult.errors.some((message) => message.includes('hash mismatch')));
  assert.ok(tamperedResult.errors.some((message) => message.includes('signature invalid')));

  const rebrokenPrev = structuredClone(log.entries);
  rebrokenPrev[1].prev_hash = 'tampered';
  const rebrokenResult = verifyReceiptLog(rebrokenPrev, keys.publicKey);
  assert.equal(rebrokenResult.ok, false);
  assert.ok(rebrokenResult.errors.some((message) => message.includes('prev_hash')));

  const missingFirst = verifyReceiptLog(log.entries.slice(1), keys.publicKey);
  assert.equal(missingFirst.ok, false);
  assert.ok(missingFirst.errors.some((message) => message.includes('prev_hash')));
});

test('mirrors entries to a JSONL file when a path is provided', () => {
  const dir = mkdtempSync(join(process.env.TMPDIR ?? tmpdir(), 'apg-receipt-'));
  try {
    const keys = generateKeyPair();
    const file = join(dir, 'receipts.jsonl');
    const log = new ReceiptLog(keys.privateKey, file);
    log.append(input());
    log.append(input({ policy_decision: 'denied', denied_reason: 'budget_exceeded', settlement_ref: null }));
    const lines = readFileSync(file, 'utf8').trim().split('\n');
    assert.equal(lines.length, 2);
    const entries = lines.map((line) => JSON.parse(line));
    const result = verifyReceiptLog(entries, keys.publicKey);
    assert.equal(result.ok, true);
    assert.equal(entries[1].body.policy_decision, 'denied');
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
