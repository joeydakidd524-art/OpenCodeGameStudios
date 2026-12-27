import test, { type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import { createServer, type Server } from 'node:http';
import { randomUUID } from 'node:crypto';
import { createPaymentProxy } from '../src/proxy.ts';
import { generateKeyPair, signToken, type SpendTokenClaims } from '../src/token.ts';
import { SpendStore } from '../src/state.ts';
import { ReceiptLog, verifyReceiptLog } from '../src/receipt.ts';
import { AutoApprove, AutoDeny, type ApprovalHandler } from '../src/approval.ts';
import {
  X402Ledger,
  decodeX402Header,
  type X402PaymentRequiredV2,
  type X402SettlementResponse,
} from '../src/x402.ts';
import { MockFacilitator, createX402ResourceHandler } from '../src/x402-facilitator.ts';
import { addressFromPrivateKey } from '../src/secp256k1.ts';

const PAYER_KEY = '0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318';
const PAYER_ADDRESS = '0x2c7536E3605D9C16a7a3D7b1898e529396a65c23';
const PAY_TO = '0x209693Bc6afc0C5328bA36FaF03C514EF312287C';
const USDC = '0x036CbD53842c5426634e7929541eC2318f3dCF7e';
const TX_HASH = '0x2222222222222222222222222222222222222222222222222222222222222222';
const NOW = 1_800_000_000;

interface SetupOptions {
  approvalHandler?: ApprovalHandler;
  tokenOverrides?: Partial<SpendTokenClaims>;
  settleFailure?: { errorReason: string; errorMessage?: string; transaction?: string };
  balance?: string;
  acceptsCount?: number;
  x402SelectRequirement?: (required: X402PaymentRequiredV2) => number | undefined;
  omitSettlementHeader?: boolean;
  noChallengeHeader?: boolean;
}

function listen(server: Server): Promise<number> {
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => {
      const address = server.address();
      if (!address || typeof address === 'string') throw new Error('no TCP address');
      resolve(address.port);
    });
  });
}

function close(server: Server): Promise<void> {
  return new Promise((resolve, reject) => server.close((error) => (error ? reject(error) : resolve())));
}

async function setup(t: TestContext, options: SetupOptions = {}) {
  const keys = generateKeyPair();
  const now = () => NOW;
  const facilitator = new MockFacilitator({
    now,
    network: 'eip155:84532',
    balances: { [PAYER_ADDRESS]: options.balance ?? '100000', [PAY_TO]: '0' },
    ...(options.settleFailure ? { settleFailure: options.settleFailure } : {}),
  });

  const challenge = (host: string) => ({
    x402Version: 2 as const,
    error: 'payment_required',
    resource: { url: `http://${host}/data`, mimeType: 'text/plain' },
    accepts: Array.from({ length: options.acceptsCount ?? 1 }, (_, index) => ({
      scheme: 'exact',
      network: 'eip155:84532',
      amount: index === 0 && (options.acceptsCount ?? 1) > 1 ? '9000' : '5000',
      asset: USDC,
      payTo: PAY_TO,
      maxTimeoutSeconds: 60,
      extra: { name: 'USDC', version: '2' },
    })),
  });

  let upstream: Server;
  if (options.omitSettlementHeader || options.noChallengeHeader) {
    upstream = createServer((req, res) => {
      const signature = req.headers['payment-signature'];
      if (typeof signature === 'string') {
        res.writeHead(200, { 'content-type': 'text/plain' });
        res.end('paid-without-proof');
        return;
      }
      const headers: Record<string, string> = { 'content-type': 'application/json' };
      if (!options.noChallengeHeader) {
        const host = req.headers.host ?? '127.0.0.1';
        headers['payment-required'] = Buffer.from(JSON.stringify(challenge(host))).toString('base64');
      }
      res.writeHead(402, headers);
      res.end(JSON.stringify({ error: 'payment_required' }));
    });
  } else {
    const handler = createX402ResourceHandler({
      challenge: (req) => challenge(req.headers.host ?? '127.0.0.1'),
      facilitator,
      handler: () => new Response('x402-paid-resource', { headers: { 'content-type': 'text/plain' } }),
    });
    upstream = createServer((req, res) => {
      void handler(req, res);
    });
  }
  const upstreamPort = await listen(upstream);

  const spendStore = new SpendStore();
  const receiptLog = new ReceiptLog(keys.privateKey);
  const ledger = new X402Ledger({ privateKey: PAYER_KEY, network: 'eip155:84532', now });
  const proxy = createPaymentProxy({
    upstreamBaseUrl: `http://127.0.0.1:${upstreamPort}`,
    publicKey: keys.publicKey,
    scope: 'x402-scope',
    ledger,
    spendStore,
    receiptLog,
    approvalHandler: options.approvalHandler ?? new AutoApprove(),
    now,
    ...(options.x402SelectRequirement ? { x402SelectRequirement: options.x402SelectRequirement } : {}),
  });
  const proxyPort = await listen(proxy);
  t.after(async () => {
    await close(proxy);
    await close(upstream);
  });

  const claims: SpendTokenClaims = {
    v: 1,
    iss: 'test-issuer',
    sub: 'agent-1',
    aud: 'x402-scope',
    budget_max: 10000,
    per_tx_max: 8000,
    allow: [PAY_TO],
    approve_over: 6000,
    expires: 4_102_444_800,
    nonce: randomUUID(),
    purpose: 'x402 proxy test',
    ...options.tokenOverrides,
  };
  const token = signToken(claims, keys.privateKey);
  const baseUrl = `http://127.0.0.1:${proxyPort}`;
  return { keys, claims, token, baseUrl, facilitator, spendStore, receiptLog };
}

async function callProxy(baseUrl: string, token: string, path = '/data'): Promise<Response> {
  return fetch(`${baseUrl}${path}`, { headers: { 'x-spend-token': token } });
}

function summaryOf(response: Response) {
  const header = response.headers.get('x-agentpay-receipt');
  assert.ok(header, 'expected X-AGENTPAY-RECEIPT header');
  return JSON.parse(Buffer.from(header, 'base64url').toString('utf8'));
}

test('x402 proxy pays an x402 v2 endpoint and relays settlement + signed receipt', async (t) => {
  const context = await setup(t);
  const response = await callProxy(context.baseUrl, context.token);
  assert.equal(response.status, 200);
  assert.equal(await response.text(), 'x402-paid-resource');

  const settlement = decodeX402Header<X402SettlementResponse>(response.headers.get('payment-response')!);
  assert.equal(settlement.success, true);
  assert.equal(settlement.network, 'eip155:84532');
  assert.equal(settlement.payer, PAYER_ADDRESS);
  assert.match(settlement.transaction, /^0x[0-9a-f]{64}$/);

  const summary = summaryOf(response);
  assert.equal(summary.policy_decision, 'allowed');
  assert.equal(summary.settlement_ref, settlement.transaction);
  assert.equal(summary.pending, undefined);

  assert.equal(context.spendStore.view(context.claims.nonce).spent, 5000);
  assert.equal(context.spendStore.view(context.claims.nonce).pending, 0);
  assert.equal(context.facilitator.balanceOf(PAYER_ADDRESS), 95000n);
  assert.equal(context.facilitator.balanceOf(PAY_TO), 5000n);
  assert.equal(context.receiptLog.entries.length, 1);
  assert.equal(context.receiptLog.entries[0].body.rail, 'x402');
  assert.equal(context.receiptLog.entries[0].body.settlement_ref, settlement.transaction);
  assert.equal(context.receiptLog.entries[0].body.amount, 5000);
  assert.equal(verifyReceiptLog(context.receiptLog.entries, context.keys.publicKey).ok, true);
});

test('x402 proxy denies a second payment over budget before signing', async (t) => {
  const context = await setup(t, { tokenOverrides: { budget_max: 6000, per_tx_max: 6000 } });
  const first = await callProxy(context.baseUrl, context.token);
  assert.equal(first.status, 200);
  const second = await callProxy(context.baseUrl, context.token);
  assert.equal(second.status, 403);
  assert.equal((await second.json()).reason, 'budget_exceeded');
  assert.equal(context.facilitator.settlements.length, 1);
  assert.equal(context.spendStore.view(context.claims.nonce).spent, 5000);
  assert.equal(context.receiptLog.entries.length, 2);
  assert.equal(context.receiptLog.entries[1].body.denied_reason, 'budget_exceeded');
  assert.equal(verifyReceiptLog(context.receiptLog.entries, context.keys.publicKey).ok, true);
});

test('x402 proxy escalates to approval and records approved_by_human', async (t) => {
  const context = await setup(t, { tokenOverrides: { approve_over: 4000 } });
  const response = await callProxy(context.baseUrl, context.token);
  assert.equal(response.status, 200);
  assert.equal(summaryOf(response).policy_decision, 'approved_by_human');
  assert.equal(context.receiptLog.entries[0].body.policy_decision, 'approved_by_human');
  assert.equal(context.facilitator.settlements.length, 1);
});

test('x402 proxy denies rejected approval without settling', async (t) => {
  const context = await setup(t, {
    tokenOverrides: { approve_over: 4000 },
    approvalHandler: new AutoDeny(),
  });
  const response = await callProxy(context.baseUrl, context.token);
  assert.equal(response.status, 403);
  assert.equal((await response.json()).reason, 'approval_rejected');
  assert.equal(context.facilitator.settlements.length, 0);
  assert.equal(context.spendStore.view(context.claims.nonce).spent, 0);
  assert.equal(context.spendStore.view(context.claims.nonce).pending, 0);
  assert.equal(context.facilitator.balanceOf(PAYER_ADDRESS), 100000n);
  assert.equal(context.receiptLog.entries[0].body.denied_reason, 'approval_rejected');
});

test('x402 proxy denies merchants not on the token allowlist', async (t) => {
  const context = await setup(t, { tokenOverrides: { allow: ['someone-else'] } });
  const response = await callProxy(context.baseUrl, context.token);
  assert.equal(response.status, 403);
  assert.equal((await response.json()).reason, 'merchant_not_allowed');
  assert.equal(context.facilitator.settlements.length, 0);
  assert.equal(context.receiptLog.entries[0].body.policy_decision, 'denied');
});

test('x402 proxy fails closed when settlement fails and releases the reservation', async (t) => {
  const context = await setup(t, {
    settleFailure: { errorReason: 'insufficient_funds', errorMessage: 'facilitator says no' },
  });
  const response = await callProxy(context.baseUrl, context.token);
  assert.equal(response.status, 502);
  const body = await response.json();
  assert.equal(body.reason, 'insufficient_funds');
  assert.equal(context.facilitator.balanceOf(PAYER_ADDRESS), 100000n);
  assert.equal(context.spendStore.view(context.claims.nonce).spent, 0);
  assert.equal(context.spendStore.view(context.claims.nonce).pending, 0);
  assert.equal(context.receiptLog.entries.length, 1);
  assert.equal(context.receiptLog.entries[0].body.policy_decision, 'denied');
  assert.equal(context.receiptLog.entries[0].body.denied_reason, 'insufficient_funds');
});

test('x402 proxy conservatively commits settlement_pending and flags the receipt', async (t) => {
  const context = await setup(t, {
    settleFailure: { errorReason: 'settlement_pending', transaction: TX_HASH },
  });
  const response = await callProxy(context.baseUrl, context.token);
  assert.equal(response.status, 402);
  const settlement = decodeX402Header<X402SettlementResponse>(response.headers.get('payment-response')!);
  assert.equal(settlement.errorReason, 'settlement_pending');
  assert.equal(settlement.transaction, TX_HASH);
  const summary = summaryOf(response);
  assert.equal(summary.pending, true);
  assert.equal(summary.settlement_ref, TX_HASH);
  assert.equal(context.spendStore.view(context.claims.nonce).spent, 5000);
  assert.equal(context.receiptLog.entries[0].body.settlement_ref, TX_HASH);
  assert.equal(context.receiptLog.entries[0].body.policy_decision, 'allowed');
  assert.equal(verifyReceiptLog(context.receiptLog.entries, context.keys.publicKey).ok, true);
});

test('x402 proxy fails and releases when PAYMENT-RESPONSE is missing', async (t) => {
  const context = await setup(t, { omitSettlementHeader: true });
  const response = await callProxy(context.baseUrl, context.token);
  assert.equal(response.status, 502);
  assert.equal((await response.json()).reason, 'missing_settlement_response');
  assert.equal(context.spendStore.view(context.claims.nonce).spent, 0);
  assert.equal(context.receiptLog.entries[0].body.denied_reason, 'missing_settlement_response');
});

test('x402 proxy rejects a 402 response without x402 challenge terms', async (t) => {
  const context = await setup(t, { noChallengeHeader: true });
  const response = await callProxy(context.baseUrl, context.token);
  assert.equal(response.status, 502);
  assert.equal((await response.json()).reason, 'invalid_payment_terms');
  assert.equal(context.receiptLog.entries.length, 0);
});

test('x402 proxy selects a non-default accepts[] requirement', async (t) => {
  const context = await setup(t, {
    acceptsCount: 2,
    x402SelectRequirement: (required) => {
      // Skip the expensive first option, pick the 5000 entry.
      return required.accepts.findIndex((entry: { amount: string }) => entry.amount === '5000');
    },
  });
  const response = await callProxy(context.baseUrl, context.token);
  assert.equal(response.status, 200);
  const summary = summaryOf(response);
  assert.equal(summary.policy_decision, 'allowed');
  assert.equal(context.spendStore.view(context.claims.nonce).spent, 5000);
  assert.equal(context.receiptLog.entries[0].body.amount, 5000);
});

test('x402 proxy payer address matches the wallet key', () => {
  const ledger = new X402Ledger({ privateKey: PAYER_KEY });
  assert.equal(ledger.address, PAYER_ADDRESS);
  assert.equal(addressFromPrivateKey(PAYER_KEY), PAYER_ADDRESS);
});
