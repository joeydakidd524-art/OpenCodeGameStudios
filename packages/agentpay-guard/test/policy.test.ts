import test from 'node:test';
import assert from 'node:assert/strict';
import { evaluatePolicy, type PaymentTerms } from '../src/policy.ts';
import type { SpendTokenClaims } from '../src/token.ts';

const NOW = 1000;

function claims(overrides: Partial<SpendTokenClaims> = {}): SpendTokenClaims {
  return {
    v: 1,
    iss: 'test-issuer',
    sub: 'agent-1',
    aud: 'test-scope',
    budget_max: 9,
    per_tx_max: 8,
    allow: ['demo-shop'],
    approve_over: 5,
    expires: 2000,
    nonce: 'nonce-1',
    ...overrides,
  };
}

const terms: PaymentTerms = {
  merchant: 'demo-shop',
  resource: '/resource',
  amount: 5,
  asset: 'USDC',
};

test('allows a payment within budget, merchant allowlist, and approval threshold', () => {
  const decision = evaluatePolicy(
    claims(),
    terms,
    { spent: 0, pending: 0 },
    NOW,
    'test-scope',
  );
  assert.equal(decision.decision, 'allowed');
});

test('denies expired token', () => {
  const decision = evaluatePolicy(claims({ expires: NOW }), terms, { spent: 0, pending: 0 }, NOW, 'test-scope');
  assert.equal(decision.decision, 'denied');
  assert.equal(decision.decision === 'denied' ? decision.reason : '', 'token_expired');
});

test('denies wrong scope', () => {
  const decision = evaluatePolicy(claims(), terms, { spent: 0, pending: 0 }, NOW, 'other-scope');
  assert.equal(decision.decision, 'denied');
  assert.equal(decision.decision === 'denied' ? decision.reason : '', 'wrong_scope');
});

test('denies invalid amount', () => {
  for (const amount of [0, -1, 1.5]) {
    const decision = evaluatePolicy(claims(), { ...terms, amount }, { spent: 0, pending: 0 }, NOW, 'test-scope');
    assert.equal(decision.decision, 'denied');
    assert.equal(decision.decision === 'denied' ? decision.reason : '', 'invalid_amount');
  }
});

test('denies merchants not on the allowlist and on the denylist', () => {
  const notAllowed = evaluatePolicy(claims(), { ...terms, merchant: 'other-shop' }, { spent: 0, pending: 0 }, NOW, 'test-scope');
  assert.equal(notAllowed.decision === 'denied' ? notAllowed.reason : '', 'merchant_not_allowed');

  const denied = evaluatePolicy(claims({ deny: ['demo-shop'] }), terms, { spent: 0, pending: 0 }, NOW, 'test-scope');
  assert.equal(denied.decision === 'denied' ? denied.reason : '', 'merchant_denied');
});

test('denies above per-transaction cap', () => {
  const decision = evaluatePolicy(claims({ per_tx_max: 4 }), terms, { spent: 0, pending: 0 }, NOW, 'test-scope');
  assert.equal(decision.decision === 'denied' ? decision.reason : '', 'per_tx_exceeded');
});

test('denies above remaining budget, counting spent and pending', () => {
  const spent = evaluatePolicy(claims(), terms, { spent: 5, pending: 0 }, NOW, 'test-scope');
  assert.equal(spent.decision === 'denied' ? spent.reason : '', 'budget_exceeded');

  const pending = evaluatePolicy(claims(), terms, { spent: 0, pending: 5 }, NOW, 'test-scope');
  assert.equal(pending.decision === 'denied' ? pending.reason : '', 'budget_exceeded');
});

test('requires approval above approve_over', () => {
  const decision = evaluatePolicy(claims({ approve_over: 4 }), terms, { spent: 0, pending: 0 }, NOW, 'test-scope');
  assert.equal(decision.decision, 'approval_required');
});

const EVM_MERCHANT = '0x209693Bc6afc0C5328bB36FaF03C514EF312287C';

test('matches EVM address merchants case-insensitively', () => {
  const decision = evaluatePolicy(
    claims({ allow: [EVM_MERCHANT] }),
    { ...terms, merchant: EVM_MERCHANT.toLowerCase() },
    { spent: 0, pending: 0 },
    NOW,
    'test-scope',
  );
  assert.equal(decision.decision, 'allowed');

  const denied = evaluatePolicy(
    claims({ deny: [EVM_MERCHANT.toLowerCase()] }),
    { ...terms, merchant: EVM_MERCHANT },
    { spent: 0, pending: 0 },
    NOW,
    'test-scope',
  );
  assert.equal(denied.decision === 'denied' ? denied.reason : '', 'merchant_denied');
});

test('non-address merchants remain case-sensitive', () => {
  const decision = evaluatePolicy(
    claims(),
    { ...terms, merchant: 'Demo-Shop' },
    { spent: 0, pending: 0 },
    NOW,
    'test-scope',
  );
  assert.equal(decision.decision === 'denied' ? decision.reason : '', 'merchant_not_allowed');
});
