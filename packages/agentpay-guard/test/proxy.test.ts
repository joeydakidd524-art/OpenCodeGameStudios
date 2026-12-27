import test, { type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import { createServer, type Server } from 'node:http';
import { randomUUID } from 'node:crypto';
import { createPaymentProxy } from '../src/proxy.ts';
import { generateKeyPair, signToken, type SpendTokenClaims } from '../src/token.ts';
import { SpendStore } from '../src/state.ts';
import { MockLedger } from '../src/ledger.ts';
import { ReceiptLog, verifyReceiptLog } from '../src/receipt.ts';
import { AutoApprove, AutoDeny, type ApprovalHandler } from '../src/approval.ts';

interface UpstreamOptions {
  amount?: number;
  merchant?: string;
}

function createPaidEndpoint(options: UpstreamOptions = {}): Server {
  const amount = options.amount ?? 5;
  const merchant = options.merchant ?? 'demo-shop';
  return createServer((req, res) => {
    const signature = req.headers['payment-signature'];
    if (typeof signature === 'string') {
      try {
        const proof = JSON.parse(Buffer.from(signature, 'base64url').toString('utf8'));
        if (proof && typeof proof.settlement_ref === 'string') {
          res.writeHead(200, { 'content-type': 'text/plain' });
          res.end('paid-resource');
          return;
        }
      } catch {
        // fall through to 402
      }
    }
    const terms = { merchant, resource: req.url ?? '/resource', amount, asset: 'USDC', network: 'mock' };
    res.writeHead(402, {
      'content-type': 'application/json',
      'payment-required': Buffer.from(JSON.stringify(terms), 'utf8').toString('base64url'),
    });
    res.end(JSON.stringify({ error: 'payment_required' }));
  });
}

async function listen(server: Server): Promise<number> {
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  if (!address || typeof address === 'string') throw new Error('Server has no TCP address');
  return address.port;
}

async function closeServer(server: Server): Promise<void> {
  await new Promise<void>((resolve, reject) => {
    server.close((error) => (error ? reject(error) : resolve()));
  });
}

interface SetupOptions {
  upstream?: UpstreamOptions;
  approvalHandler?: ApprovalHandler;
  now?: () => number;
  tokenOverrides?: Partial<SpendTokenClaims>;
  budget?: number;
  maxBodyBytes?: number;
}

async function setup(t: TestContext, options: SetupOptions = {}) {
  const keys = generateKeyPair();
  const upstream = createPaidEndpoint(options.upstream);
  const upstreamPort = await listen(upstream);
  const ledger = new MockLedger('funder', options.budget ?? 100);
  const spendStore = new SpendStore();
  const receiptLog = new ReceiptLog(keys.privateKey);
  const approvalHandler = options.approvalHandler ?? new AutoApprove();
  const proxy = createPaymentProxy({
    upstreamBaseUrl: `http://127.0.0.1:${upstreamPort}`,
    publicKey: keys.publicKey,
    scope: 'test-scope',
    ledger,
    spendStore,
    receiptLog,
    approvalHandler,
    ...(options.now ? { now: options.now } : {}),
    ...(options.maxBodyBytes ? { maxBodyBytes: options.maxBodyBytes } : {}),
  });
  const proxyPort = await listen(proxy);
  t.after(async () => {
    await closeServer(proxy);
    await closeServer(upstream);
  });
  const claims: SpendTokenClaims = {
    v: 1,
    iss: 'test-issuer',
    sub: 'agent-1',
    aud: 'test-scope',
    budget_max: 9,
    per_tx_max: 8,
    allow: ['demo-shop'],
    approve_over: 5,
    expires: 4_102_444_800,
    nonce: randomUUID(),
    purpose: 'proxy test',
    ...options.tokenOverrides,
  };
  const token = signToken(claims, keys.privateKey);
  const baseUrl = `http://127.0.0.1:${proxyPort}`;
  return { keys, claims, token, baseUrl, ledger, spendStore, receiptLog };
}

async function callProxy(baseUrl: string, path: string, token?: string): Promise<Response> {
  return fetch(`${baseUrl}${path}`, {
    headers: token ? { 'x-spend-token': token } : {},
  });
}

test('pays a 402 endpoint within policy and returns signed receipt + resource', async (t) => {
  const context = await setup(t);
  const response = await callProxy(context.baseUrl, '/resource', context.token);
  assert.equal(response.status, 200);
  assert.equal(await response.text(), 'paid-resource');
  const receiptHeader = response.headers.get('payment-response');
  assert.ok(receiptHeader);
  const receiptSummary = JSON.parse(Buffer.from(receiptHeader, 'base64url').toString('utf8'));
  assert.equal(receiptSummary.policy_decision, 'allowed');
  assert.equal(receiptSummary.settlement_ref, 'mock:1');

  assert.equal(context.ledger.balance('funder'), 95);
  assert.equal(context.ledger.balance('demo-shop'), 5);
  assert.deepEqual(context.spendStore.view(context.claims.nonce), { spent: 5, pending: 0 });
  assert.equal(context.receiptLog.entries.length, 1);
  assert.equal(context.receiptLog.entries[0].body.policy_decision, 'allowed');
  assert.equal(
    verifyReceiptLog(context.receiptLog.entries, context.keys.publicKey).ok,
    true,
  );
});

test('denies a second payment that would exceed the token budget', async (t) => {
  const context = await setup(t);
  const first = await callProxy(context.baseUrl, '/resource', context.token);
  assert.equal(first.status, 200);
  const second = await callProxy(context.baseUrl, '/resource', context.token);
  assert.equal(second.status, 403);
  const body = await second.json();
  assert.equal(body.reason, 'budget_exceeded');
  assert.equal(context.ledger.balance('funder'), 95);
  assert.equal(context.ledger.balance('demo-shop'), 5);
  assert.equal(context.receiptLog.entries.length, 2);
  assert.equal(context.receiptLog.entries[1].body.policy_decision, 'denied');
  assert.equal(context.receiptLog.entries[1].body.denied_reason, 'budget_exceeded');
  assert.equal(verifyReceiptLog(context.receiptLog.entries, context.keys.publicKey).ok, true);
});

test('escalates to the approval handler and records approved_by_human', async (t) => {
  const context = await setup(t, { approvalHandler: new AutoApprove(), tokenOverrides: { approve_over: 2 } });
  const response = await callProxy(context.baseUrl, '/resource', context.token);
  assert.equal(response.status, 200);
  assert.equal(context.receiptLog.entries[0].body.policy_decision, 'approved_by_human');
  assert.equal(context.ledger.balance('demo-shop'), 5);
});

test('denies when the approval handler rejects', async (t) => {
  const context = await setup(t, { approvalHandler: new AutoDeny(), tokenOverrides: { approve_over: 2 } });
  const response = await callProxy(context.baseUrl, '/resource', context.token);
  assert.equal(response.status, 403);
  assert.equal((await response.json()).reason, 'approval_rejected');
  assert.equal(context.ledger.balance('funder'), 100);
  assert.equal(context.spendStore.view(context.claims.nonce).spent, 0);
  assert.equal(context.receiptLog.entries[0].body.policy_decision, 'denied');
  assert.equal(context.receiptLog.entries[0].body.denied_reason, 'approval_rejected');
});

test('denies wrong scope, expired, and disallowed tokens before settlement', async (t) => {
  const wrongScope = await setup(t, { tokenOverrides: { aud: 'other-scope' } });
  const wrongScopeResponse = await callProxy(wrongScope.baseUrl, '/resource', wrongScope.token);
  assert.equal(wrongScopeResponse.status, 403);
  assert.equal((await wrongScopeResponse.json()).reason, 'wrong_scope');
  assert.equal(wrongScope.ledger.balance('funder'), 100);

  const expired = await setup(t, { now: () => 5000, tokenOverrides: { expires: 4000 } });
  const expiredResponse = await callProxy(expired.baseUrl, '/resource', expired.token);
  assert.equal(expiredResponse.status, 403);
  assert.equal((await expiredResponse.json()).reason, 'token_expired');

  const notAllowed = await setup(t, { tokenOverrides: { allow: ['other-shop'] } });
  const notAllowedResponse = await callProxy(notAllowed.baseUrl, '/resource', notAllowed.token);
  assert.equal(notAllowedResponse.status, 403);
  assert.equal((await notAllowedResponse.json()).reason, 'merchant_not_allowed');
});

test('returns 401 without a token and 403 + denial receipt for a forged token', async (t) => {
  const context = await setup(t);
  const missing = await callProxy(context.baseUrl, '/resource');
  assert.equal(missing.status, 401);
  assert.equal((await missing.json()).reason, 'missing_token');
  assert.equal(context.receiptLog.entries.length, 0);

  const forged = await callProxy(context.baseUrl, '/resource', 'forged.signature');
  assert.equal(forged.status, 403);
  assert.equal((await forged.json()).reason, 'bad_signature');
  assert.equal(context.receiptLog.entries.length, 1);
  assert.equal(context.receiptLog.entries[0].body.policy_decision, 'denied');
  assert.equal(context.receiptLog.entries[0].body.denied_reason, 'bad_signature');
  assert.equal(verifyReceiptLog(context.receiptLog.entries, context.keys.publicKey).ok, true);
});

test('fails closed when the funder balance is insufficient', async (t) => {
  const context = await setup(t, { budget: 3 });
  const response = await callProxy(context.baseUrl, '/resource', context.token);
  assert.equal(response.status, 502);
  assert.equal((await response.json()).reason, 'insufficient_funds');
  assert.equal(context.ledger.balance('funder'), 3);
  assert.equal(context.spendStore.view(context.claims.nonce).spent, 0);
  assert.equal(context.receiptLog.entries[0].body.denied_reason, 'insufficient_funds');
});

function createFreeEndpoint(): Server {
  return createServer((req, res) => {
    res.writeHead(200, { 'content-type': 'text/plain' });
    res.end('free-content');
  });
}

test('does not relay a non-402 upstream response to a caller with a forged token', async (t) => {
  const upstream = createFreeEndpoint();
  const upstreamPort = await listen(upstream);
  const keys = generateKeyPair();
  const proxy = createPaymentProxy({
    upstreamBaseUrl: `http://127.0.0.1:${upstreamPort}`,
    publicKey: keys.publicKey,
    scope: 'test-scope',
    ledger: new MockLedger('funder', 100),
    spendStore: new SpendStore(),
    receiptLog: new ReceiptLog(keys.privateKey),
    approvalHandler: new AutoApprove(),
  });
  const proxyPort = await listen(proxy);
  t.after(async () => {
    await closeServer(proxy);
    await closeServer(upstream);
  });

  const forged = await fetch(`http://127.0.0.1:${proxyPort}/resource`, {
    headers: { 'x-spend-token': 'forged.signature' },
  });
  assert.equal(forged.status, 403);
  assert.equal(await forged.text(), '{"decision":"denied","reason":"bad_signature"}');

  // A valid token still receives the free content.
  const claims: SpendTokenClaims = {
    v: 1,
    iss: 'test-issuer',
    sub: 'agent-1',
    aud: 'test-scope',
    budget_max: 9,
    per_tx_max: 8,
    allow: ['demo-shop'],
    approve_over: 5,
    expires: 4_102_444_800,
    nonce: randomUUID(),
  };
  const token = signToken(claims, keys.privateKey);
  const ok = await fetch(`http://127.0.0.1:${proxyPort}/resource`, {
    headers: { 'x-spend-token': token },
  });
  assert.equal(ok.status, 200);
  assert.equal(await ok.text(), 'free-content');
});

test('re-checks policy after the approval wait; denies when the token expired during the wait', async (t) => {
  const clock = { now: 0 };
  const approvalHandler = {
    async request() {
      clock.now = 5000;
      return true;
    },
  };
  const context = await setup(t, {
    now: () => clock.now,
    tokenOverrides: { expires: 1000, approve_over: 4 },
    approvalHandler,
  });
  const response = await callProxy(context.baseUrl, '/resource', context.token);
  assert.equal(response.status, 403);
  assert.equal((await response.json()).reason, 'token_expired');
  assert.equal(context.spendStore.view(context.claims.nonce).spent, 0);
  assert.equal(context.spendStore.view(context.claims.nonce).pending, 0);
  assert.equal(context.receiptLog.entries.length, 1);
  assert.equal(context.receiptLog.entries[0].body.policy_decision, 'denied');
  assert.equal(context.receiptLog.entries[0].body.denied_reason, 'token_expired');
});

test('rejects request bodies over maxBodyBytes with 413', async (t) => {
  const context = await setup(t, { maxBodyBytes: 16 });
  const response = await fetch(`${context.baseUrl}/resource`, {
    method: 'POST',
    headers: { 'x-spend-token': context.token, 'content-type': 'text/plain' },
    body: 'x'.repeat(17),
  });
  assert.equal(response.status, 413);
  assert.equal((await response.json()).reason, 'body_too_large');
});

test('rejects upstream response bodies over maxBodyBytes with 413', async (t) => {
  // A free endpoint that emits a body larger than the configured cap.
  const upstreamServer = createServer((req, res) => {
    res.writeHead(200, { 'content-type': 'text/plain' });
    res.end('x'.repeat(100));
  });
  const upstreamPort = await listen(upstreamServer);
  const keys = generateKeyPair();
  const proxy = createPaymentProxy({
    upstreamBaseUrl: `http://127.0.0.1:${upstreamPort}`,
    publicKey: keys.publicKey,
    scope: 'test-scope',
    ledger: new MockLedger('funder', 100),
    spendStore: new SpendStore(),
    receiptLog: new ReceiptLog(keys.privateKey),
    approvalHandler: new AutoApprove(),
    maxBodyBytes: 16,
  });
  const proxyPort = await listen(proxy);
  t.after(async () => {
    await closeServer(proxy);
    await closeServer(upstreamServer);
  });

  const claims: SpendTokenClaims = {
    v: 1,
    iss: 'test-issuer',
    sub: 'agent-1',
    aud: 'test-scope',
    budget_max: 9,
    per_tx_max: 8,
    allow: ['demo-shop'],
    approve_over: 5,
    expires: 4_102_444_800,
    nonce: randomUUID(),
  };
  const token = signToken(claims, keys.privateKey);
  const response = await fetch(`http://127.0.0.1:${proxyPort}/resource`, {
    headers: { 'x-spend-token': token },
  });
  assert.equal(response.status, 413);
  assert.equal((await response.json()).reason, 'body_too_large');
});
