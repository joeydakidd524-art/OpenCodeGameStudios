import test, { type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomUUID } from 'node:crypto';
import {
  AutoApprove,
  MockFacilitator,
  ReceiptLog,
  SpendStore,
  X402Ledger,
  buildAuditBundle,
  createPaymentProxy,
  decodeX402Header,
  generateKeyPair,
  signToken,
  verifyReceiptLog,
  type ReceiptEntry,
  type SpendTokenClaims,
  type X402PaymentRequiredV2,
  type X402SettlementResponse,
} from '../src/index.ts';
import {
  BASE_SEPOLIA_USDC,
  createStoreServer,
  loadCatalog,
  priceToAtomic,
  type StoreCatalog,
} from '../../../apps/3d-store/server.ts';

const PAYER_KEY = '0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318';
const PAYER_ADDRESS = '0x2c7536E3605D9C16a7a3D7b1898e529396a65c23';
const PAY_TO = '0x209693Bc6afc0C5328bA36FaF03C514EF312287C';
const NETWORK = 'eip155:84532';
const ZIP_BYTES = Buffer.from('PK\u0003\u0004fake-zip-payload-for-the-store-test');
const PREVIEW_BYTES = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x4a, 0x46, 0x49, 0x46]);

const HERE = dirname(fileURLToPath(import.meta.url));

function listen(server: Server): Promise<number> {
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => resolve((server.address() as AddressInfo).port));
  });
}

function close(server: Server): Promise<void> {
  return new Promise((resolve, reject) => server.close((error) => (error ? reject(error) : resolve())));
}

function makeStoreRoot(t: TestContext, catalog: StoreCatalog = {
  brand: 'Test Store',
  products: [
    {
      slug: 'sample-cube',
      title: 'Sample Cube',
      price: 5,
      preview: 'products/sample-cube/preview.jpg',
    },
  ],
}): string {
  const root = mkdtempSync(join(HERE, '.tmp-store-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  writeFileSync(join(root, 'catalog.json'), JSON.stringify(catalog, null, 2));
  mkdirSync(join(root, 'dist'), { recursive: true });
  writeFileSync(join(root, 'dist', 'sample-cube.zip'), ZIP_BYTES);
  mkdirSync(join(root, 'products', 'sample-cube'), { recursive: true });
  writeFileSync(join(root, 'products', 'sample-cube', 'preview.jpg'), PREVIEW_BYTES);
  return root;
}

interface SetupOptions {
  tokenOverrides?: Partial<SpendTokenClaims>;
  priceAtomic?: string;
  balances?: Record<string, string>;
  settleFailure?: { errorReason: string; errorMessage?: string; transaction?: string };
}

async function setupProxy(t: TestContext, options: SetupOptions = {}) {
  const root = makeStoreRoot(t);
  const keys = generateKeyPair();
  const facilitator = new MockFacilitator({
    network: NETWORK,
    balances: options.balances ?? { [PAYER_ADDRESS]: '100000', [PAY_TO]: '0' },
    ...(options.settleFailure ? { settleFailure: options.settleFailure } : {}),
  });
  const store = createStoreServer({
    root,
    payTo: PAY_TO,
    network: NETWORK,
    priceAtomic: options.priceAtomic ?? '5000',
    facilitator,
  });
  const storePort = await listen(store);

  const spendStore = new SpendStore();
  const receiptLog = new ReceiptLog(keys.privateKey);
  const proxy = createPaymentProxy({
    upstreamBaseUrl: `http://127.0.0.1:${storePort}`,
    publicKey: keys.publicKey,
    scope: 'store-scope',
    ledger: new X402Ledger({ privateKey: PAYER_KEY, network: NETWORK }),
    spendStore,
    receiptLog,
    approvalHandler: new AutoApprove(),
  });
  const proxyPort = await listen(proxy);

  t.after(async () => {
    await close(proxy);
    await close(store);
  });

  const claims: SpendTokenClaims = {
    v: 1,
    iss: 'test-issuer',
    sub: 'agent-1',
    aud: 'store-scope',
    budget_max: 10000,
    per_tx_max: 8000,
    allow: [PAY_TO],
    approve_over: 6000,
    expires: 4_102_444_800,
    nonce: randomUUID(),
    purpose: 'buy sample-cube.zip',
    ...options.tokenOverrides,
  };
  const token = signToken(claims, keys.privateKey);
  return {
    root,
    keys,
    claims,
    token,
    facilitator,
    spendStore,
    receiptLog,
    storeUrl: `http://127.0.0.1:${storePort}`,
    proxyUrl: `http://127.0.0.1:${proxyPort}`,
  };
}

function summaryOf(response: Response) {
  const header = response.headers.get('x-agentpay-receipt');
  assert.ok(header, 'expected X-AGENTPAY-RECEIPT header');
  return JSON.parse(Buffer.from(header, 'base64url').toString('utf8'));
}

test('priceToAtomic converts catalog USD prices to 6-decimal atomic units', () => {
  assert.equal(priceToAtomic(5), '5000000');
  assert.equal(priceToAtomic(19), '19000000');
  assert.equal(priceToAtomic(0.01), '10000');
  assert.equal(priceToAtomic(1.5), '1500000');
  for (const bad of [0, -1, Number.NaN, Number.POSITIVE_INFINITY]) {
    assert.throws(() => priceToAtomic(bad), /Invalid product price/);
  }
});

test('public endpoints are open and unpaid downloads return an x402 v2 challenge', async (t) => {
  const root = makeStoreRoot(t);
  const facilitator = new MockFacilitator({ network: NETWORK });
  const store = createStoreServer({ root, payTo: PAY_TO, network: NETWORK, facilitator });
  const port = await listen(store);
  t.after(() => close(store));
  const base = `http://127.0.0.1:${port}`;

  const health = await fetch(`${base}/health`);
  assert.equal(health.status, 200);
  assert.deepEqual(await health.json(), { ok: true, name: '3d-store', paid: true });

  const catalogResponse = await fetch(`${base}/catalog.json`);
  assert.equal(catalogResponse.status, 200);
  const catalog = (await catalogResponse.json()) as StoreCatalog & {
    products: Array<{ slug: string; price_atomic: string; download_url: string; paid: boolean }>;
  };
  assert.equal(catalog.products[0].slug, 'sample-cube');
  assert.equal(catalog.products[0].price_atomic, '5000000');
  assert.equal(catalog.products[0].download_url, '/download/sample-cube.zip');
  assert.equal(catalog.products[0].paid, true);

  const preview = await fetch(`${base}/preview/sample-cube`);
  assert.equal(preview.status, 200);
  assert.equal(preview.headers.get('content-type'), 'image/jpeg');
  assert.deepEqual(Buffer.from(await preview.arrayBuffer()), PREVIEW_BYTES);

  const missingPreview = await fetch(`${base}/preview/missing`);
  assert.equal(missingPreview.status, 404);

  const unpaid = await fetch(`${base}/download/sample-cube.zip`);
  assert.equal(unpaid.status, 402);
  assert.equal((await unpaid.json()).error, 'payment_required');
  const challenge = decodeX402Header<X402PaymentRequiredV2>(unpaid.headers.get('payment-required')!);
  assert.equal(challenge.x402Version, 2);
  assert.equal(challenge.accepts.length, 1);
  assert.deepEqual(challenge.accepts[0], {
    scheme: 'exact',
    network: NETWORK,
    amount: '5000000',
    asset: BASE_SEPOLIA_USDC,
    payTo: PAY_TO,
    maxTimeoutSeconds: 60,
    extra: { name: 'USDC', version: '2' },
  });
  assert.match(challenge.resource.url, /\/download\/sample-cube\.zip$/);

  const missingProduct = await fetch(`${base}/download/missing.zip`);
  assert.equal(missingProduct.status, 404);
  assert.equal((await missingProduct.json()).error, 'product_not_found');

  const post = await fetch(`${base}/health`, { method: 'POST' });
  assert.equal(post.status, 405);
});

test('proxy pays for the store download and returns exact bytes with a verified receipt', async (t) => {
  const context = await setupProxy(t);
  const response = await fetch(`${context.proxyUrl}/download/sample-cube.zip`, {
    headers: { 'x-spend-token': context.token },
  });
  assert.equal(response.status, 200);
  assert.equal(response.headers.get('content-type'), 'application/zip');
  assert.equal(response.headers.get('x-3d-store-product'), 'sample-cube');
  assert.deepEqual(Buffer.from(await response.arrayBuffer()), ZIP_BYTES);

  const settlement = decodeX402Header<X402SettlementResponse>(response.headers.get('payment-response')!);
  assert.equal(settlement.success, true);
  assert.equal(settlement.payer, PAYER_ADDRESS);
  assert.equal(settlement.amount, '5000');
  assert.equal(settlement.network, NETWORK);

  const summary = summaryOf(response);
  assert.equal(summary.policy_decision, 'allowed');
  assert.equal(summary.pending, undefined);
  assert.equal(summary.settlement_ref, settlement.transaction);

  assert.equal(context.spendStore.view(context.claims.nonce).spent, 5000);
  assert.equal(context.spendStore.view(context.claims.nonce).pending, 0);
  assert.equal(context.facilitator.balanceOf(PAYER_ADDRESS), 95000n);
  assert.equal(context.facilitator.balanceOf(PAY_TO), 5000n);

  assert.equal(context.receiptLog.entries.length, 1);
  const entry = context.receiptLog.entries[0];
  assert.equal(entry.body.merchant, PAY_TO);
  assert.match(entry.body.resource, /\/download\/sample-cube\.zip$/);
  assert.equal(entry.body.asset, BASE_SEPOLIA_USDC);
  assert.equal(entry.body.rail, 'x402');
  assert.equal(entry.body.amount, 5000);
  assert.equal(entry.body.settlement_ref, settlement.transaction);
  assert.equal(verifyReceiptLog(context.receiptLog.entries, context.keys.publicKey).ok, true);

  const bundle = buildAuditBundle(context.receiptLog.entries, context.keys.publicKey);
  assert.equal(bundle.verified, true);
  assert.equal(bundle.summary.receipts, 1);
  assert.deepEqual(bundle.summary.decisions, { allowed: 1 });
  assert.equal(bundle.summary.approved_or_allowed, 1);
  assert.equal(bundle.summary.denied, 0);
  assert.deepEqual(bundle.summary.totals_by_asset, { [BASE_SEPOLIA_USDC]: 5000 });
  assert.deepEqual(bundle.summary.merchants, { [PAY_TO]: 1 });
});

test('proxy denies a store purchase over budget without settling', async (t) => {
  const context = await setupProxy(t, {
    tokenOverrides: { budget_max: 4000, per_tx_max: 8000 },
  });
  const response = await fetch(`${context.proxyUrl}/download/sample-cube.zip`, {
    headers: { 'x-spend-token': context.token },
  });
  assert.equal(response.status, 403);
  assert.equal((await response.json()).reason, 'budget_exceeded');
  assert.equal(context.facilitator.settlements.length, 0);
  assert.equal(context.facilitator.balanceOf(PAYER_ADDRESS), 100000n);
  assert.equal(context.facilitator.balanceOf(PAY_TO), 0n);
  assert.equal(context.spendStore.view(context.claims.nonce).spent, 0);
  assert.equal(context.spendStore.view(context.claims.nonce).pending, 0);
  assert.equal(context.receiptLog.entries.length, 1);
  assert.equal(context.receiptLog.entries[0].body.policy_decision, 'denied');
  assert.equal(context.receiptLog.entries[0].body.denied_reason, 'budget_exceeded');
  assert.equal(verifyReceiptLog(context.receiptLog.entries, context.keys.publicKey).ok, true);

  const bundle = buildAuditBundle(context.receiptLog.entries, context.keys.publicKey);
  assert.equal(bundle.verified, true);
  assert.deepEqual(bundle.summary.denied_reasons, { budget_exceeded: 1 });
  assert.deepEqual(bundle.summary.totals_by_asset, {});
});

test('proxy flags settlement_pending for a store download', async (t) => {
  const tx = `0x${'b'.repeat(64)}`;
  const context = await setupProxy(t, {
    settleFailure: { errorReason: 'settlement_pending', transaction: tx },
  });
  const response = await fetch(`${context.proxyUrl}/download/sample-cube.zip`, {
    headers: { 'x-spend-token': context.token },
  });
  assert.equal(response.status, 402);
  const summary = summaryOf(response);
  assert.equal(summary.pending, true);
  assert.equal(summary.settlement_ref, tx);
  assert.equal(context.spendStore.view(context.claims.nonce).spent, 5000);
  assert.equal(context.receiptLog.entries[0].body.settlement_ref, tx);
  assert.equal(verifyReceiptLog(context.receiptLog.entries, context.keys.publicKey).ok, true);
});

test('open mode serves downloads for free and marks the catalog unpaid', async (t) => {
  const root = makeStoreRoot(t);
  const store = createStoreServer({
    root,
    open: true,
    facilitator: new MockFacilitator({ network: NETWORK }),
  });
  const port = await listen(store);
  t.after(() => close(store));
  const base = `http://127.0.0.1:${port}`;

  const health = await (await fetch(`${base}/health`)).json();
  assert.equal(health.paid, false);

  const catalog = (await (await fetch(`${base}/catalog.json`)).json()) as {
    products: Array<{ paid: boolean }>;
  };
  assert.equal(catalog.products[0].paid, false);

  const download = await fetch(`${base}/download/sample-cube.zip`);
  assert.equal(download.status, 200);
  assert.equal(download.headers.get('content-type'), 'application/zip');
  assert.equal(download.headers.get('payment-response'), null);
  assert.deepEqual(Buffer.from(await download.arrayBuffer()), ZIP_BYTES);

  const head = await fetch(`${base}/download/sample-cube.zip`, { method: 'HEAD' });
  assert.equal(head.status, 200);
  assert.equal((await head.arrayBuffer()).byteLength, 0);
});

test('loadCatalog validates slugs and createStoreServer requires payTo in paid mode', (t) => {
  const root = makeStoreRoot(t);
  assert.equal(loadCatalog(root).products[0].slug, 'sample-cube');

  const badRoot = makeStoreRoot(t, {
    products: [{ slug: '../escape', title: 'Bad', price: 1 }],
  });
  assert.throws(() => loadCatalog(badRoot), /invalid product slug/);

  assert.throws(
    () =>
      createStoreServer({
        root,
        facilitator: new MockFacilitator({ network: NETWORK }),
      }),
    /valid EVM --pay-to address/,
  );

  assert.throws(
    () =>
      createStoreServer({
        root,
        payTo: PAY_TO,
        priceAtomic: '0',
        facilitator: new MockFacilitator({ network: NETWORK }),
      }),
    /greater than zero/,
  );
});

test('buildAuditBundle reports errors and verified=false for a tampered log', async (t) => {
  const context = await setupProxy(t);
  const response = await fetch(`${context.proxyUrl}/download/sample-cube.zip`, {
    headers: { 'x-spend-token': context.token },
  });
  assert.equal(response.status, 200);
  const entries = structuredClone(context.receiptLog.entries) as ReceiptEntry[];
  entries[0].body.amount = 1;
  const bundle = buildAuditBundle(entries, context.keys.publicKey);
  assert.equal(bundle.verified, false);
  assert.ok(bundle.errors.length >= 1);
  assert.match(bundle.errors.join('\n'), /hash mismatch/);
});
