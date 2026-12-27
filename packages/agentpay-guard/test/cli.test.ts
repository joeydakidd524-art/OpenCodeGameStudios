import test, { type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ReceiptLog } from '../src/receipt.ts';
import { generateKeyPair, signToken, type SpendTokenClaims } from '../src/token.ts';

const HERE = dirname(fileURLToPath(import.meta.url));
const CLI = join(HERE, '..', 'src', 'cli.ts');

function tempDir(t: TestContext): string {
  const dir = mkdtempSync(join(HERE, '.tmp-cli-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  return dir;
}

function runCli(args: string[]): { status: number | null; stdout: string; stderr: string } {
  const result = spawnSync(process.execPath, [CLI, ...args], { encoding: 'utf8' });
  return { status: result.status, stdout: result.stdout, stderr: result.stderr };
}

function makeFixture(t: TestContext) {
  const dir = tempDir(t);
  const keys = generateKeyPair();
  const pubPath = join(dir, 'issuer.pub.pem');
  writeFileSync(pubPath, keys.publicKey);

  const claims: SpendTokenClaims = {
    v: 1,
    iss: 'cli-test',
    sub: 'agent-1',
    aud: 'store-scope',
    budget_max: 10000,
    per_tx_max: 5000,
    allow: ['0x209693Bc6afc0C5328bA36FaF03C514EF312287C'],
    approve_over: 6000,
    expires: 4_102_444_800,
    nonce: 'cli-nonce-1',
    purpose: 'cli test token',
  };
  const token = signToken(claims, keys.privateKey);

  const log = new ReceiptLog(keys.privateKey);
  log.append({
    agent: 'agent-1',
    token_nonce: 'cli-nonce-1',
    merchant: '0x209693Bc6afc0C5328bA36FaF03C514EF312287C',
    resource: '/download/sample-cube.zip',
    amount: 5000,
    asset: '0x036CbD53842c5426634e7929541eC2318f3dCF7e',
    rail: 'x402',
    settlement_ref: `0x${'a'.repeat(64)}`,
    policy_decision: 'allowed',
    issued_at: 1000,
  });
  log.append({
    agent: 'agent-1',
    token_nonce: 'cli-nonce-1',
    merchant: '0x209693Bc6afc0C5328bA36FaF03C514EF312287C',
    resource: '/download/sample-cube.zip',
    amount: 5000,
    asset: '0x036CbD53842c5426634e7929541eC2318f3dCF7e',
    rail: 'x402',
    settlement_ref: null,
    policy_decision: 'denied',
    denied_reason: 'budget_exceeded',
    issued_at: 1001,
  });
  const logPath = join(dir, 'receipts.jsonl');
  writeFileSync(logPath, log.entries.map((entry) => JSON.stringify(entry)).join('\n') + '\n');
  return { dir, keys, pubPath, token, claims, log, logPath };
}

test('apg token verify validates a token offline and checks --scope', (t) => {
  const fixture = makeFixture(t);

  const ok = runCli(['token', 'verify', fixture.token, '--pubkey', fixture.pubPath, '--scope', 'store-scope']);
  assert.equal(ok.status, 0, ok.stderr);
  const payload = JSON.parse(ok.stdout);
  assert.equal(payload.valid, true);
  assert.equal(payload.expired, false);
  assert.deepEqual(payload.claims, fixture.claims);

  const wrongScope = runCli(['token', 'verify', fixture.token, '--pubkey', fixture.pubPath, '--scope', 'other']);
  assert.equal(wrongScope.status, 1);
  assert.match(wrongScope.stderr, /does not match expected other/);

  const tampered = `${fixture.token.split('.')[0]}.${Buffer.from('{"tampered":true}').toString('base64url')}`;
  const bad = runCli(['token', 'verify', tampered, '--pubkey', fixture.pubPath]);
  assert.equal(bad.status, 1);
  assert.match(bad.stderr, /^FAILED:/);
});

test('apg audit export writes a verified bundle and marks tampering', (t) => {
  const fixture = makeFixture(t);
  const outPath = join(fixture.dir, 'bundle.json');

  const exported = runCli([
    'audit',
    'export',
    fixture.logPath,
    '--pubkey',
    fixture.pubPath,
    '--out',
    outPath,
  ]);
  assert.equal(exported.status, 0, exported.stderr);
  assert.match(exported.stdout, /OK: wrote audit bundle \(2 receipts\)/);
  assert.equal(statSync(outPath).mode & 0o777, 0o600);
  const bundle = JSON.parse(readFileSync(outPath, 'utf8'));
  assert.equal(bundle.v, 1);
  assert.equal(bundle.verified, true);
  assert.deepEqual(bundle.errors, []);
  assert.equal(bundle.summary.receipts, 2);
  assert.deepEqual(bundle.summary.decisions, { allowed: 1, denied: 1 });
  assert.equal(bundle.summary.approved_or_allowed, 1);
  assert.equal(bundle.summary.denied, 1);
  assert.deepEqual(bundle.summary.denied_reasons, { budget_exceeded: 1 });
  assert.deepEqual(bundle.summary.totals_by_asset, {
    '0x036CbD53842c5426634e7929541eC2318f3dCF7e': 5000,
  });
  assert.deepEqual(bundle.summary.rails, { x402: 2 });
  assert.equal(bundle.entries.length, 2);
  assert.equal(bundle.summary.first_issued_at, 1000);
  assert.equal(bundle.summary.last_issued_at, 1001);

  const summary = runCli(['audit', 'summary', fixture.logPath, '--pubkey', fixture.pubPath]);
  assert.equal(summary.status, 0, summary.stderr);
  assert.deepEqual(JSON.parse(summary.stdout), bundle.summary);

  const tampered = structuredClone(fixture.log.entries);
  (tampered[0].body as { amount: number }).amount = 1;
  const tamperedPath = join(fixture.dir, 'tampered.jsonl');
  writeFileSync(tamperedPath, tampered.map((entry) => JSON.stringify(entry)).join('\n') + '\n');
  const rejected = runCli(['audit', 'export', tamperedPath, '--pubkey', fixture.pubPath]);
  assert.equal(rejected.status, 1);
  assert.match(rejected.stderr, /FAILED: receipt log did not verify/);
  assert.equal(rejected.stdout, '');
});

test('apg audit export rejects logs signed by a different key', (t) => {
  const fixture = makeFixture(t);
  const other = generateKeyPair();
  const otherPub = join(fixture.dir, 'other.pub.pem');
  writeFileSync(otherPub, other.publicKey);
  const rejected = runCli(['audit', 'export', fixture.logPath, '--pubkey', otherPub]);
  assert.equal(rejected.status, 1);
  assert.match(rejected.stderr, /signature invalid/);
});

test('apg verify accepts a valid log and rejects a broken chain', (t) => {
  const fixture = makeFixture(t);
  const ok = runCli(['verify', fixture.logPath, '--pubkey', fixture.pubPath]);
  assert.equal(ok.status, 0);
  assert.match(ok.stdout, /OK: 2 receipt\(s\) verified/);

  const entries = structuredClone(fixture.log.entries);
  entries[1].prev_hash = 'broken';
  const brokenPath = join(fixture.dir, 'broken.jsonl');
  writeFileSync(brokenPath, entries.map((entry) => JSON.stringify(entry)).join('\n') + '\n');
  const broken = runCli(['verify', brokenPath, '--pubkey', fixture.pubPath]);
  assert.equal(broken.status, 1);
  assert.match(broken.stderr, /prev_hash/);
});
