/**
 * Phase 1 demo (no real money):
 *   node demo/demo.ts
 *
 * Starts a fake paid endpoint, the payment proxy with a mock ledger, and a
 * scripted agent that makes three purchases:
 *   1. /cheap   (5 units) — auto-allowed under a 5-unit approval threshold
 *   2. /premium (8 units) — above threshold, escalated to the approval handler
 *   3. /expensive (12 units) — above the per-transaction cap, denied
 */
import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import {
  AutoApprove,
  MockLedger,
  ReceiptLog,
  SpendStore,
  createPaymentProxy,
  generateKeyPair,
  signToken,
  verifyReceiptLog,
} from '../src/index.ts';

const prices: Record<string, number> = {
  '/cheap': 5,
  '/premium': 8,
  '/expensive': 12,
};

function startPaidEndpoint() {
  return createServer((req, res) => {
    const path = req.url ?? '/';
    const signature = req.headers['payment-signature'];
    if (typeof signature === 'string') {
      const proof = JSON.parse(Buffer.from(signature, 'base64url').toString('utf8'));
      res.writeHead(200, { 'content-type': 'application/json' });
      res.end(JSON.stringify({ asset: 'sample-cube.zip', paid_with: proof.settlement_ref }));
      return;
    }
    const amount = prices[path];
    if (!amount) {
      res.writeHead(404, { 'content-type': 'application/json' });
      res.end(JSON.stringify({ error: 'not_found' }));
      return;
    }
    const terms = { merchant: 'demo-shop', resource: path, amount, asset: 'USDC', network: 'mock' };
    res.writeHead(402, {
      'content-type': 'application/json',
      'payment-required': Buffer.from(JSON.stringify(terms), 'utf8').toString('base64url'),
    });
    res.end(JSON.stringify({ error: 'payment_required' }));
  });
}

function listen(server: ReturnType<typeof createServer>): Promise<number> {
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => {
      resolve((server.address() as AddressInfo).port);
    });
  });
}

async function main(): Promise<void> {
  const keys = generateKeyPair();
  const upstream = startPaidEndpoint();
  const upstreamPort = await listen(upstream);

  const ledger = new MockLedger('agent-funder', 100);
  const spendStore = new SpendStore();
  const receiptLog = new ReceiptLog(keys.privateKey);
  const proxy = createPaymentProxy({
    upstreamBaseUrl: `http://127.0.0.1:${upstreamPort}`,
    publicKey: keys.publicKey,
    scope: 'demo-proxy',
    ledger,
    spendStore,
    receiptLog,
    // Real deployments use ConsoleApproval (y/N prompt); the demo auto-approves.
    approvalHandler: new AutoApprove(),
  });
  const proxyPort = await listen(proxy);
  const baseUrl = `http://127.0.0.1:${proxyPort}`;

  const claims = {
    v: 1 as const,
    iss: 'demo-issuer',
    sub: 'demo-agent',
    aud: 'demo-proxy',
    budget_max: 20,
    per_tx_max: 10,
    allow: ['demo-shop'],
    approve_over: 5,
    expires: Math.floor(Date.now() / 1000) + 3600,
    nonce: 'demo-token-1',
    purpose: 'buy 3D assets for demo',
  };
  const token = signToken(claims, keys.privateKey);

  for (const path of ['/cheap', '/premium', '/expensive']) {
    const response = await fetch(`${baseUrl}${path}`, { headers: { 'x-spend-token': token } });
    const body = await response.json();
    console.log(`${path} -> HTTP ${response.status}`, JSON.stringify(body));
  }

  const summary = {
    receipts: receiptLog.entries.map((entry) => ({
      merchant: entry.body.merchant,
      resource: entry.body.resource,
      amount: entry.body.amount,
      decision: entry.body.policy_decision,
      denied_reason: entry.body.denied_reason,
      settlement_ref: entry.body.settlement_ref,
    })),
    receipts_verified: verifyReceiptLog(receiptLog.entries, keys.publicKey).ok,
    funder_balance: ledger.balance('agent-funder'),
    merchant_balance: ledger.balance('demo-shop'),
  };
  console.log('\nSummary:');
  console.log(JSON.stringify(summary, null, 2));

  proxy.close();
  upstream.close();
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
