/**
 * Phase 3 demo — the 3D Store app as the first internal paid service.
 *
 *   node demo/3d-store-demo.ts
 *
 * Flow:
 *   1. Package apps/3d-store/products/sample-cube into dist/sample-cube.zip
 *      if it is missing (runs the existing package.py).
 *   2. Serve the store with apps/3d-store/server.ts using a MockFacilitator
 *      (offline, no real funds) and the catalog price of 5 USDC.
 *   3. An agent buys sample-cube.zip through the AgentPay Guard proxy:
 *      the proxy enforces the token, pays x402, relays the zip, and records
 *      a signed receipt.
 *   4. The same agent tries again: denied by budget, no settlement.
 *   5. The receipt log verifies offline and exports an audit summary.
 */
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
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
  type SpendTokenClaims,
  type X402SettlementResponse,
} from '../src/index.ts';
import { createStoreServer, priceToAtomic } from '../../../apps/3d-store/server.ts';

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = resolve(HERE, '../../..');
const STORE_ROOT = join(REPO_ROOT, 'apps/3d-store');

const PAYER_KEY = '0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318';
const PAYER_ADDRESS = '0x2c7536E3605D9C16a7a3D7b1898e529396a65c23';
const PAY_TO = '0x209693Bc6afc0C5328bA36FaF03C514EF312287C';
const NETWORK = 'eip155:84532';

function listen(server: Server): Promise<number> {
  return new Promise((resolvePort) => {
    server.listen(0, '127.0.0.1', () => {
      resolvePort((server.address() as AddressInfo).port);
    });
  });
}

function close(server: Server): Promise<void> {
  return new Promise((resolveClose, reject) => {
    server.close((error) => (error ? reject(error) : resolveClose()));
  });
}

function ensureSampleZip(): string {
  const zipPath = join(STORE_ROOT, 'dist', 'sample-cube.zip');
  if (!existsSync(zipPath)) {
    mkdirSync(join(STORE_ROOT, 'dist'), { recursive: true });
    const result = spawnSync('python3', ['package.py', 'products/sample-cube'], {
      cwd: STORE_ROOT,
      encoding: 'utf8',
    });
    if (result.status !== 0) {
      throw new Error(
        `python3 package.py failed (${result.status}): ${result.stderr || result.stdout}`,
      );
    }
  }
  return zipPath;
}

async function main(): Promise<void> {
  const zipPath = ensureSampleZip();
  const zipBytes = readFileSync(zipPath);

  const catalog = JSON.parse(readFileSync(join(STORE_ROOT, 'catalog.json'), 'utf8')) as {
    products: Array<{ slug: string; price: number }>;
  };
  const product = catalog.products.find((entry) => entry.slug === 'sample-cube');
  if (!product) throw new Error('sample-cube missing from catalog.json');
  const priceAtomic = priceToAtomic(product.price);
  const priceNumber = Number(priceAtomic);

  const keys = generateKeyPair();
  const facilitator = new MockFacilitator({
    network: NETWORK,
    balances: { [PAYER_ADDRESS]: (priceNumber * 3).toString(), [PAY_TO]: '0' },
  });

  const store = createStoreServer({
    root: STORE_ROOT,
    payTo: PAY_TO,
    network: NETWORK,
    facilitator,
  });
  const storePort = await listen(store);

  // Public catalog is readable without a token.
  const publicCatalog = (await (
    await fetch(`http://127.0.0.1:${storePort}/catalog.json`)
  ).json()) as { products: Array<{ slug: string; price_atomic: string; download_url: string }> };
  const catalogEntry = publicCatalog.products.find((entry) => entry.slug === 'sample-cube');

  const spendStore = new SpendStore();
  const receiptLog = new ReceiptLog(keys.privateKey);
  const proxy = createPaymentProxy({
    upstreamBaseUrl: `http://127.0.0.1:${storePort}`,
    publicKey: keys.publicKey,
    scope: '3d-store',
    ledger: new X402Ledger({ privateKey: PAYER_KEY, network: NETWORK }),
    spendStore,
    receiptLog,
    approvalHandler: new AutoApprove(),
  });
  const proxyPort = await listen(proxy);

  const claims: SpendTokenClaims = {
    v: 1,
    iss: 'demo-issuer',
    sub: 'demo-agent',
    aud: '3d-store',
    budget_max: priceNumber + Math.floor(priceNumber / 2),
    per_tx_max: priceNumber,
    allow: [PAY_TO],
    approve_over: priceNumber * 2,
    expires: Math.floor(Date.now() / 1000) + 3600,
    nonce: 'demo-3d-store-1',
    purpose: 'buy sample-cube.zip for the demo',
  };
  const token = signToken(claims, keys.privateKey);
  const url = `http://127.0.0.1:${proxyPort}/download/sample-cube.zip`;

  const first = await fetch(url, { headers: { 'x-spend-token': token } });
  const firstBytes = Buffer.from(await first.arrayBuffer());
  const receiptHeader = first.headers.get('x-agentpay-receipt');
  const receiptSummary = receiptHeader
    ? JSON.parse(Buffer.from(receiptHeader, 'base64url').toString('utf8'))
    : undefined;
  const protocolHeader = first.headers.get('payment-response');
  const settlement = protocolHeader
    ? decodeX402Header<X402SettlementResponse>(protocolHeader)
    : undefined;

  const second = await fetch(url, { headers: { 'x-spend-token': token } });
  const secondBody = (await second.json()) as { reason?: string };

  const verification = verifyReceiptLog(receiptLog.entries, keys.publicKey);
  const audit = buildAuditBundle(receiptLog.entries, keys.publicKey);

  // Write the receipt log so it can also be inspected with the CLI.
  const outPath = process.env.AGENTPAY_DEMO_LOG;
  if (outPath) {
    writeFileSync(
      outPath,
      `${receiptLog.entries.map((entry) => JSON.stringify(entry)).join('\n')}\n`,
      { mode: 0o600 },
    );
  }

  const result = {
    store: {
      public_catalog_status: catalogEntry ? 200 : 500,
      sample_cube_price_usd: product.price,
      sample_cube_price_atomic: catalogEntry?.price_atomic,
      download_url: catalogEntry?.download_url,
    },
    purchase: {
      http_status: first.status,
      bytes_match_package: firstBytes.equals(zipBytes),
      bytes: firstBytes.length,
      product_header: first.headers.get('x-3d-store-product'),
      settlement: settlement
        ? {
            success: settlement.success,
            transaction: settlement.transaction,
            payer: settlement.payer,
            amount: settlement.amount,
            network: settlement.network,
          }
        : undefined,
      receipt: receiptSummary,
      spent: spendStore.view(claims.nonce).spent,
    },
    second_purchase: {
      http_status: second.status,
      reason: secondBody.reason,
      spent: spendStore.view(claims.nonce).spent,
      settlements: facilitator.settlements.length,
    },
    balances: {
      payer: facilitator.balanceOf(PAYER_ADDRESS).toString(),
      payee: facilitator.balanceOf(PAY_TO).toString(),
    },
    audit: {
      verified: verification.ok,
      summary: audit.summary,
    },
  };

  await close(proxy);
  await close(store);
  console.log(JSON.stringify(result, null, 2));

  if (
    first.status !== 200 ||
    !firstBytes.equals(zipBytes) ||
    second.status !== 403 ||
    secondBody.reason !== 'budget_exceeded' ||
    !verification.ok
  ) {
    process.exitCode = 1;
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
