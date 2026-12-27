import test from 'node:test';
import assert from 'node:assert/strict';
import {
  TokenError,
  generateKeyPair,
  signToken,
  validateClaims,
  verifyToken,
  type SpendTokenClaims,
} from '../src/token.ts';

function baseClaims(overrides: Partial<SpendTokenClaims> = {}): SpendTokenClaims {
  return {
    v: 1,
    iss: 'test-issuer',
    sub: 'agent-1',
    aud: 'test-scope',
    budget_max: 50,
    per_tx_max: 20,
    allow: ['demo-shop'],
    approve_over: 10,
    expires: 4_102_444_800,
    nonce: 'nonce-1',
    purpose: 'unit test',
    ...overrides,
  };
}

test('signToken and verifyToken round-trip claims', () => {
  const keys = generateKeyPair();
  const claims = baseClaims();
  const token = signToken(claims, keys.privateKey);
  const verified = verifyToken(token, keys.publicKey);
  assert.deepEqual(verified, claims);
});

test('verifyToken rejects a tampered payload', () => {
  const keys = generateKeyPair();
  const token = signToken(baseClaims(), keys.privateKey);
  const [, signature] = token.split('.');
  const forgedPayload = Buffer.from(
    JSON.stringify(baseClaims({ budget_max: 999_999 })),
    'utf8',
  ).toString('base64url');
  assert.throws(
    () => verifyToken(`${forgedPayload}.${signature}`, keys.publicKey),
    (error: unknown) => error instanceof TokenError && error.code === 'bad_signature',
  );
});

test('verifyToken rejects a token signed by a different key', () => {
  const issuer = generateKeyPair();
  const other = generateKeyPair();
  const token = signToken(baseClaims(), issuer.privateKey);
  assert.throws(
    () => verifyToken(token, other.publicKey),
    (error: unknown) => error instanceof TokenError && error.code === 'bad_signature',
  );
});

test('verifyToken rejects malformed tokens', () => {
  const keys = generateKeyPair();
  assert.throws(
    () => verifyToken('not-a-token', keys.publicKey),
    (error: unknown) => error instanceof TokenError && error.code === 'malformed_token',
  );
});

test('validateClaims rejects invalid budget and missing fields', () => {
  assert.throws(
    () => validateClaims(baseClaims({ budget_max: -1 })),
    (error: unknown) => error instanceof TokenError && error.code === 'malformed_payload',
  );
  assert.throws(
    () => validateClaims(baseClaims({ sub: '' })),
    (error: unknown) => error instanceof TokenError && error.code === 'malformed_payload',
  );
});
