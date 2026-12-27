/**
 * Phase 2 demo (x402 v2, offline — MockFacilitator, no real money):
 *   node demo/x402-demo.ts
 *
 * Runs an x402 v2 paid endpoint (EIP-3009 USDC shape on Base Sepolia) behind
 * the AgentPay Guard proxy with the pure-TypeScript X402Ledger signer. Three
 * scenarios:
 *   1. allowed       — pay 0.005 USDC, relay settlement + signed receipt
 *   2. pending       — facilitator returns settlement_pending with a tx hash;
 *                      the proxy commits the budget conservatively
 *   3. failed settle — facilitator rejects; the proxy fails closed and releases
 */
import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import {
  AutoApprove,
  MockFacilitator,
  ReceiptLog,
  SpendStore,
  X402Ledger,
  createPaymentProxy,
  createX402ResourceHandler,
  decodeX402Header,
  generateKeyPair,
  signToken,
  verifyReceiptLog,
  type ApprovalHandler,
  type MockFacilitatorOptions,
  type SpendTokenClaims,
  type X402PaymentRequiredV2,
  type X402SettlementResponse,
} from '../src/index.ts';

const PAYER_KEY = '0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318';
const PAYER_ADDRESS = '0x2c7536E3605D9C16a7a3D7b1898e529396a65c23';
const PAY_TO = '0x209693Bc6afc0C5328bA36FaF03C514EF312287C';
const USDC = '0x036CbD53842c5426634e7929541eC2318f3dCF7e';
const NETWORK = 'eip155:84532';
const PENDING_TX = '0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';

function listen(server: Server): Promise<number> {
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => {
      resolve((server.address() as AddressInfo).port);
    });
  });
}

function close(server: Server): Promise<void> {
  return new Promise((resolve, reject) => server.close((error) => (error ? reject(error) : resolve())));
}

interface ScenarioOptions {
  facilitator?: MockFacilitatorOptions;
  approvalHandler?: ApprovalHandler;
  claims?: Partial<SpendTokenClaims>;
}

async function runScenario(label: string, options: ScenarioOptions = {}) {
  const keys = generateKeyPair();
  const facilitator = new MockFacilitator({
    network: NETWORK,
    balances: { [PAYER_ADDRESS]: '100000', [PAY_TO]: '0' },
    ...options.facilitator,
  });

  const resourceHandler = createX402ResourceHandler({
    challenge: (req) => ({
      x402Version: 2,
      error: 'payment_required',
      resource: {
        url: `http://${req.headers.host ?? '127.0.0.1'}${req.url ?? '/'}`,
        description: 'sample-cube.zip',
        mimeType: 'application/zip',
      },
      accepts: [
        {
          scheme: 'exact',
          network: NETWORK,
          amount: '5000',
          asset: USDC,
          payTo: PAY_TO,
          maxTimeoutSeconds: 60,
          extra: { name: 'USDC', version: '2' },
        },
      ],
    }) satisfies X402PaymentRequiredV2,
    facilitator,
    handler: () => new Response('sample-cube.zip bytes', { headers: { 'content-type': 'application/zip' } }),
  });
  const upstream = createServer((req, res) => {
    void resourceHandler(req, res);
  });
  const upstreamPort = await listen(upstream);

  const spendStore = new SpendStore();
  const receiptLog = new ReceiptLog(keys.privateKey);
  const proxy = createPaymentProxy({
    upstreamBaseUrl: `http://127.0.0.1:${upstreamPort}`,
    publicKey: keys.publicKey,
    scope: 'x402-demo',
    ledger: new X402Ledger({ privateKey: PAYER_KEY, network: NETWORK }),
    spendStore,
    receiptLog,
    approvalHandler: options.approvalHandler ?? new AutoApprove(),
  });
  const proxyPort = await listen(proxy);

  const claims: SpendTokenClaims = {
    v: 1,
    iss: 'demo-issuer',
    sub: 'demo-agent',
    aud: 'x402-demo',
    budget_max: 10000,
    per_tx_max: 8000,
    allow: [PAY_TO],
    approve_over: 6000,
    expires: Math.floor(Date.now() / 1000) + 3600,
    nonce: `demo-${label}`,
    purpose: 'buy sample-cube.zip',
    ...options.claims,
  };
  const token = signToken(claims, keys.privateKey);

  const response = await fetch(`http://127.0.0.1:${proxyPort}/sample-cube.zip`, {
    headers: { 'x-spend-token': token },
  });
  const body = await response.text();
  const protocol = response.headers.get('payment-response');
  const receiptHeader = response.headers.get('x-agentpay-receipt');
  const settlement = protocol ? decodeX402Header<X402SettlementResponse>(protocol) : undefined;
  const receiptSummary = receiptHeader
    ? JSON.parse(Buffer.from(receiptHeader, 'base64url').toString('utf8'))
    : undefined;
  const result = {
    scenario: label,
    http_status: response.status,
    body: body.slice(0, 200),
    settlement: settlement
      ? {
          success: settlement.success,
          errorReason: settlement.errorReason,
          transaction: settlement.transaction,
          network: settlement.network,
        }
      : undefined,
    receipt: receiptSummary,
    spend_state: spendStore.view(claims.nonce),
    payer_balance: facilitator.balanceOf(PAYER_ADDRESS).toString(),
    payee_balance: facilitator.balanceOf(PAY_TO).toString(),
    receipts_verified: verifyReceiptLog(receiptLog.entries, keys.publicKey).ok,
  };

  await close(proxy);
  await close(upstream);
  return result;
}

async function main(): Promise<void> {
  const results = [
    await runScenario('allowed'),
    await runScenario('pending', {
      facilitator: {
        settleFailure: { errorReason: 'settlement_pending', transaction: PENDING_TX },
      },
    }),
    await runScenario('failed_settlement', {
      facilitator: {
        settleFailure: { errorReason: 'insufficient_funds', errorMessage: 'facilitator says no' },
      },
    }),
    await runScenario('approval_required', {
      approvalHandler: {
        request: async () => true,
      },
      claims: { approve_over: 4000 },
    }),
  ];
  console.log(JSON.stringify(results, null, 2));
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
