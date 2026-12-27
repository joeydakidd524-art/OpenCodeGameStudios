import test, { type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import { createServer, type Server } from 'node:http';
import {
  X402Ledger,
  chainIdFromNetwork,
  decodeX402Header,
  encodeX402Header,
  parseX402PaymentRequired,
  type X402PaymentPayloadV2,
  type X402PaymentRequiredV2,
  type X402PaymentRequirementV2,
  type X402SettlementResponse,
} from '../src/x402.ts';
import {
  FacilitatorError,
  HttpFacilitator,
  MockFacilitator,
  createX402ResourceHandler,
  type X402Facilitator,
} from '../src/x402-facilitator.ts';
import { LedgerError } from '../src/ledger.ts';
import { sameAddress } from '../src/secp256k1.ts';

const PAYER_KEY = '0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318';
const PAYER_ADDRESS = '0x2c7536E3605D9C16a7a3D7b1898e529396a65c23';
const PAY_TO = '0x209693Bc6afc0C5328bA36FaF03C514EF312287C';
const USDC = '0x036CbD53842c5426634e7929541eC2318f3dCF7e';
const TX_HASH =
  '0x1111111111111111111111111111111111111111111111111111111111111111';

function requirement(overrides: Partial<X402PaymentRequirementV2> = {}): X402PaymentRequirementV2 {
  return {
    scheme: 'exact',
    network: 'eip155:84532',
    amount: '5000',
    asset: USDC,
    payTo: PAY_TO,
    maxTimeoutSeconds: 60,
    extra: { name: 'USDC', version: '2' },
    ...overrides,
  };
}

function challenge(overrides: Partial<X402PaymentRequiredV2> = {}): X402PaymentRequiredV2 {
  return {
    x402Version: 2,
    error: 'payment_required',
    resource: {
      url: 'https://example.test/paid-data',
      description: 'Paid data',
      mimeType: 'application/json',
    },
    accepts: [requirement()],
    ...overrides,
  };
}

function settlementHeader(settlement: X402SettlementResponse): Response {
  return new Response(JSON.stringify({ ok: true }), {
    status: 200,
    headers: { 'content-type': 'application/json', 'payment-response': encodeX402Header(settlement) },
  });
}

const fixedNow = () => 1_800_000_000;

async function prepareLedger(ledger: X402Ledger) {
  const terms = parseX402PaymentRequired(challenge());
  assert.ok(terms);
  const prepared = await ledger.prepare(terms);
  const payload = decodeX402Header<X402PaymentPayloadV2>(prepared.headers['PAYMENT-SIGNATURE']);
  return { terms, prepared, payload };
}

test('encodeX402Header/decodeX402Header round-trip Base64 and Base64url', () => {
  const value = { hello: 'world', n: 2 };
  const encoded = encodeX402Header(value);
  assert.deepEqual(decodeX402Header(encoded), value);
  assert.deepEqual(decodeX402Header(encoded.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')), value);
});

test('parseX402PaymentRequired normalizes a v2 challenge into PaymentTerms', () => {
  const parsed = parseX402PaymentRequired(challenge());
  assert.ok(parsed);
  assert.equal(parsed.merchant, PAY_TO);
  assert.equal(parsed.payTo, PAY_TO);
  assert.equal(parsed.resource, 'https://example.test/paid-data');
  assert.equal(parsed.amount, 5000);
  assert.equal(parsed.asset, USDC);
  assert.equal(parsed.network, 'eip155:84532');
  assert.equal(parsed.scheme, 'exact');
  assert.equal(parsed.x402?.index, 0);
  assert.equal(parsed.x402?.requirement.amount, '5000');
});

test('parseX402PaymentRequired honors selectRequirement and rejects malformed challenges', () => {
  const multi = challenge({
    accepts: [
      requirement({ network: 'eip155:8453', asset: USDC }),
      requirement({ amount: '25' }),
    ],
  });
  const selected = parseX402PaymentRequired(multi, { selectRequirement: () => 1 });
  assert.equal(selected?.amount, 25);
  assert.equal(selected?.x402?.index, 1);
  assert.equal(parseX402PaymentRequired(multi, { selectRequirement: () => 9 }), null);

  assert.equal(parseX402PaymentRequired({ x402Version: 1, accepts: [] }), null);
  assert.equal(parseX402PaymentRequired({ x402Version: 2, accepts: [] }), null);
  assert.equal(parseX402PaymentRequired(challenge({ accepts: [] })), null);
  assert.equal(parseX402PaymentRequired(challenge({ accepts: [requirement({ amount: '0' })] })), null);
  assert.equal(parseX402PaymentRequired(challenge({ accepts: [requirement({ amount: '1.5' })] })), null);
  assert.equal(
    parseX402PaymentRequired(challenge({ accepts: [requirement({ maxTimeoutSeconds: 0 })] })),
    null,
  );
  assert.equal(
    parseX402PaymentRequired(challenge({ resource: { url: '' } })),
    null,
  );
});

test('chainIdFromNetwork parses CAIP-2 eip155 networks only', () => {
  assert.equal(chainIdFromNetwork('eip155:84532'), 84532);
  assert.equal(chainIdFromNetwork('eip155:8453'), 8453);
  assert.equal(chainIdFromNetwork('solana:abc'), null);
  assert.equal(chainIdFromNetwork('eip155:0'), null);
  assert.equal(chainIdFromNetwork('eip155:not-a-number'), null);
});

test('X402Ledger prepares a signed EIP-3009 x402 payload', async () => {
  const ledger = new X402Ledger({ privateKey: PAYER_KEY, network: 'eip155:84532', now: fixedNow });
  const { terms, prepared, payload } = await prepareLedger(ledger);

  assert.equal(ledger.rail, 'x402');
  assert.ok(sameAddress(ledger.address, PAYER_ADDRESS));
  assert.equal(payload.x402Version, 2);
  assert.equal(payload.accepted.scheme, 'exact');
  assert.equal(payload.accepted.network, 'eip155:84532');
  assert.equal(payload.accepted.amount, '5000');
  assert.equal(payload.resource?.url, terms.resource);
  assert.equal(payload.payload.authorization.from, PAYER_ADDRESS);
  assert.equal(payload.payload.authorization.to, PAY_TO);
  assert.equal(payload.payload.authorization.value, '5000');
  assert.equal(payload.payload.authorization.validAfter, '0');
  assert.equal(payload.payload.authorization.validBefore, String(fixedNow() + 60));
  assert.match(payload.payload.authorization.nonce, /^0x[0-9a-f]{64}$/);
  assert.match(payload.payload.signature, /^0x[0-9a-f]{130}$/);

  // The signature must verify against the MockFacilitator before settlement.
  const facilitator = new MockFacilitator({ now: fixedNow });
  const verification = await facilitator.verify(payload, terms.x402!.requirement);
  assert.equal(verification.isValid, true);
  assert.equal(verification.payer, PAYER_ADDRESS);

  // unsettled cancel expires the authorization without touching state
  prepared.cancel();
});

test('X402Ledger settle accepts a successful settlement and validates its fields', async () => {
  const ledger = new X402Ledger({ privateKey: PAYER_KEY, now: fixedNow });
  const { prepared } = await prepareLedger(ledger);

  const settled = await prepared.settle(
    settlementHeader({
      success: true,
      transaction: TX_HASH,
      network: 'eip155:84532',
      payer: PAYER_ADDRESS,
      amount: '5000',
    }),
  );
  assert.deepEqual(settled, {
    ref: TX_HASH,
    rail: 'x402',
    amount: 5000,
    asset: USDC,
  });

  await assert.rejects(
    () => prepared.settle(settlementHeader({ success: true, transaction: TX_HASH, network: 'eip155:8453' })),
    (error: unknown) => error instanceof LedgerError && error.code === 'network_mismatch',
  );
  // A settlement that claims a different amount than the requirement is rejected.
  await assert.rejects(
    () =>
      prepared.settle(
        settlementHeader({ success: true, transaction: TX_HASH, network: 'eip155:84532', amount: '4999' }),
      ),
    (error: unknown) => error instanceof LedgerError && error.code === 'amount_mismatch',
  );
  // A settlement that claims a different asset than the requirement is rejected.
  await assert.rejects(
    () =>
      prepared.settle(
        settlementHeader({
          success: true,
          transaction: TX_HASH,
          network: 'eip155:84532',
          amount: '5000',
          asset: '0x0000000000000000000000000000000000000000',
        }),
      ),
    (error: unknown) => error instanceof LedgerError && error.code === 'asset_mismatch',
  );
  await assert.rejects(
    () =>
      prepared.settle(
        settlementHeader({ success: true, transaction: TX_HASH, network: 'eip155:84532', payer: PAY_TO }),
      ),
    (error: unknown) => error instanceof LedgerError && error.code === 'payer_mismatch',
  );
  await assert.rejects(
    () => prepared.settle(settlementHeader({ success: true, transaction: '', network: 'eip155:84532' })),
    (error: unknown) => error instanceof LedgerError && error.code === 'missing_transaction',
  );
  await assert.rejects(
    () =>
      prepared.settle(
        settlementHeader({
          success: false,
          errorReason: 'insufficient_funds',
          errorMessage: 'no money',
          transaction: '',
          network: 'eip155:84532',
        }),
      ),
    (error: unknown) => error instanceof LedgerError && error.code === 'insufficient_funds',
  );
  await assert.rejects(
    () => prepared.settle(new Response('{}', { status: 200 })),
    (error: unknown) => error instanceof LedgerError && error.code === 'missing_settlement_response',
  );
});

test('X402Ledger settle records settlement_pending when a tx was broadcast', async () => {
  const ledger = new X402Ledger({ privateKey: PAYER_KEY, now: fixedNow });
  const { prepared } = await prepareLedger(ledger);
  const pending = await prepared.settle(
    settlementHeader({
      success: false,
      errorReason: 'settlement_pending',
      errorMessage: 'not confirmed yet',
      transaction: TX_HASH,
      network: 'eip155:84532',
    }),
  );
  assert.deepEqual(pending, {
    ref: TX_HASH,
    rail: 'x402',
    amount: 5000,
    asset: USDC,
    pending: true,
  });

  // Pending without a broadcast hash is not trustworthy.
  await assert.rejects(
    () =>
      prepared.settle(
        settlementHeader({
          success: false,
          errorReason: 'settlement_pending',
          transaction: '',
          network: 'eip155:84532',
        }),
      ),
    (error: unknown) => error instanceof LedgerError && error.code === 'missing_transaction',
  );
});

test('X402Ledger rejects unsupported requirements before signing', async () => {
  const ledger = new X402Ledger({ privateKey: PAYER_KEY, now: fixedNow });
  const cases: Array<[X402PaymentRequirementV2, string]> = [
    [requirement({ scheme: 'upto' }), 'unsupported_scheme'],
    [requirement({ network: 'solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp' }), 'network_not_supported'],
    [requirement({ extra: { name: 'USDC', version: '2', assetTransferMethod: 'permit2' } }), 'unsupported_payment_method'],
    [requirement({ extra: { name: 'USDC', version: '2', paymentFlow: 'intent' } }), 'unsupported_payment_flow'],
    [requirement({ extra: { version: '2' } }), 'invalid_payment_requirements'],
    [requirement({ extra: { name: 'USDC' } }), 'invalid_payment_requirements'],
    [requirement({ asset: 'not-an-address' }), 'invalid_payment_requirements'],
    [requirement({ payTo: 'not-an-address' }), 'invalid_payment_requirements'],
  ];
  for (const [badRequirement, code] of cases) {
    const terms = parseX402PaymentRequired(challenge({ accepts: [badRequirement] }));
    assert.ok(terms, `challenge for ${code} should parse`);
    await assert.rejects(
      () => ledger.prepare(terms),
      (error: unknown) => error instanceof LedgerError && error.code === code,
      `expected ${code}`,
    );
  }
  const restricted = new X402Ledger({ privateKey: PAYER_KEY, network: 'eip155:8453', now: fixedNow });
  const terms = parseX402PaymentRequired(challenge());
  assert.ok(terms);
  await assert.rejects(
    () => restricted.prepare(terms),
    (error: unknown) => error instanceof LedgerError && error.code === 'network_not_supported',
  );
});

test('MockFacilitator validates signatures, windows, nonces, and balances', async () => {
  const ledger = new X402Ledger({ privateKey: PAYER_KEY, now: fixedNow });
  const { terms, payload } = await prepareLedger(ledger);
  const req = terms.x402!.requirement;
  const balances = {
    [PAYER_ADDRESS]: '10000',
    [PAY_TO]: '0',
  };
  const facilitator = new MockFacilitator({ now: fixedNow, network: 'eip155:84532', balances });

  assert.equal((await facilitator.verify(payload, req)).isValid, true);
  const settled = await facilitator.settle(payload, req);
  assert.equal(settled.success, true);
  assert.equal(settled.network, 'eip155:84532');
  assert.equal(settled.payer, PAYER_ADDRESS);
  assert.match(settled.transaction, /^0x[0-9a-f]{64}$/);
  assert.equal(facilitator.balanceOf(PAYER_ADDRESS), 5000n);
  assert.equal(facilitator.balanceOf(PAY_TO), 5000n);

  // Replay is rejected after settlement.
  const replay = await facilitator.verify(payload, req);
  assert.equal(replay.isValid, false);
  assert.equal(replay.invalidReason, 'invalid_transaction_state');

  // Wrong recipient / amount / signature
  const wrongRecipient = structuredClone(payload);
  wrongRecipient.payload.authorization.to = PAYER_ADDRESS;
  assert.equal((await facilitator.verify(wrongRecipient, req)).isValid, false);

  const wrongAmount = structuredClone(payload);
  wrongAmount.payload.authorization.value = '1';
  assert.equal((await facilitator.verify(wrongAmount, req)).isValid, false);

  const tampered = structuredClone(payload);
  const sig = tampered.payload.signature;
  tampered.payload.signature = `0x${sig[2] === '0' ? '1' : '0'}${sig.slice(3)}`;
  assert.equal((await facilitator.verify(tampered, req)).invalidReason, 'invalid_exact_evm_payload_signature');

  // Expired authorization window
  const future = new MockFacilitator({ now: () => fixedNow() + 60 });
  assert.equal(
    (await future.verify(payload, req)).invalidReason,
    'invalid_exact_evm_payload_authorization_valid_before',
  );

  // Insufficient balance
  const poor = new MockFacilitator({ now: fixedNow, balances: { [PAYER_ADDRESS]: '10' } });
  assert.equal((await poor.verify(payload, req)).invalidReason, 'insufficient_funds');

  // Wrong network configuration
  const mainnet = new MockFacilitator({ now: fixedNow, network: 'eip155:8453' });
  assert.equal((await mainnet.verify(payload, req)).invalidReason, 'invalid_network');
});

test('MockFacilitator can simulate settlement_pending and failures', async () => {
  const ledger = new X402Ledger({ privateKey: PAYER_KEY, now: fixedNow });
  const { terms, payload } = await prepareLedger(ledger);
  const req = terms.x402!.requirement;

  const pendingFacilitator = new MockFacilitator({
    now: fixedNow,
    settleFailure: { errorReason: 'settlement_pending', transaction: TX_HASH },
  });
  const pending = await pendingFacilitator.settle(payload, req);
  assert.equal(pending.success, false);
  assert.equal(pending.errorReason, 'settlement_pending');
  assert.equal(pending.transaction, TX_HASH);
  assert.equal(pending.network, 'eip155:84532');

  const failing = new MockFacilitator({
    now: fixedNow,
    settleFailure: { errorReason: 'insufficient_funds', errorMessage: 'broke' },
  });
  const failed = await failing.settle(payload, req);
  assert.equal(failed.success, false);
  assert.equal(failed.transaction, '');
  assert.equal(failed.errorMessage, 'broke');
});

test('HttpFacilitator posts x402 v2 request bodies and surfaces errors', async () => {
  const calls: Array<{ url: string; body: unknown }> = [];
  const fakeFetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.endsWith('/supported')) {
      return Response.json({
        kinds: [{ x402Version: 2, scheme: 'exact', network: 'eip155:84532' }],
        extensions: [],
        signers: {},
      });
    }
    calls.push({ url, body: JSON.parse(String(init?.body)) });
    if (url.endsWith('/verify')) {
      return Response.json({ isValid: true, payer: PAYER_ADDRESS });
    }
    if (url.endsWith('/settle')) {
      return Response.json({
        success: true,
        transaction: TX_HASH,
        network: 'eip155:84532',
        payer: PAYER_ADDRESS,
      });
    }
    return new Response('not found', { status: 404 });
  }) as typeof fetch;

  const facilitator = new HttpFacilitator({ baseUrl: 'https://facilitator.test/', fetchImpl: fakeFetch });
  const req = requirement();
  const payload = {
    x402Version: 2 as const,
    accepted: req,
    payload: { signature: '0x', authorization: { from: PAYER_ADDRESS, to: PAY_TO, value: '5000', validAfter: '0', validBefore: '1', nonce: `0x${'1'.repeat(64)}` } },
  };
  const verified = await facilitator.verify(payload, req);
  assert.equal(verified.isValid, true);
  const settled = await facilitator.settle(payload, req);
  assert.equal(settled.success, true);
  assert.equal(calls.length, 2);
  assert.equal(calls[0].url, 'https://facilitator.test/verify');
  assert.deepEqual(calls[0].body, { x402Version: 2, paymentPayload: payload, paymentRequirements: req });
  assert.equal(calls[1].url, 'https://facilitator.test/settle');
  const supported = await facilitator.supported();
  assert.equal(supported.kinds[0].network, 'eip155:84532');

  const failing = new HttpFacilitator({
    baseUrl: 'https://facilitator.test',
    fetchImpl: (async () => new Response('upstream down', { status: 503 })) as typeof fetch,
  });
  await assert.rejects(
    () => failing.verify(payload, req),
    (error: unknown) => error instanceof FacilitatorError && error.code === 'facilitator_http_error' && error.status === 503,
  );
});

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

test('createX402ResourceHandler runs challenge -> verify -> execute -> settle', async (t) => {
  const facilitator = new MockFacilitator({ now: () => fixedNow() });
  const handler = createX402ResourceHandler({
    challenge: challenge(),
    facilitator,
    corsOrigin: 'https://agent.example',
    handler: (_req, context) =>
      Response.json({ paid: true, payer: context.payer, amount: context.requirement.amount }),
  });
  const server = createServer((req, res) => {
    void handler(req, res);
  });
  const port = await listen(server);
  t.after(() => close(server));
  const url = `http://127.0.0.1:${port}/paid-data`;

  // Preflight is free.
  const options = await fetch(url, { method: 'OPTIONS' });
  assert.equal(options.status, 204);
  assert.match(options.headers.get('access-control-expose-headers') ?? '', /PAYMENT-REQUIRED/);

  // Unpaid gets 402 with a decodable challenge.
  const unpaid = await fetch(url);
  assert.equal(unpaid.status, 402);
  const required = decodeX402Header<X402PaymentRequiredV2>(unpaid.headers.get('payment-required')!);
  assert.equal(required.x402Version, 2);
  assert.equal(required.accepts[0].scheme, 'exact');
  assert.equal(unpaid.headers.get('access-control-allow-origin'), 'https://agent.example');

  // Prepare a signed payment and submit it.
  const ledger = new X402Ledger({ privateKey: PAYER_KEY, now: () => fixedNow() });
  const terms = parseX402PaymentRequired(required)!;
  const prepared = await ledger.prepare(terms);
  const paid = await fetch(url, {
    headers: { 'payment-signature': prepared.headers['PAYMENT-SIGNATURE'] },
  });
  assert.equal(paid.status, 200);
  assert.deepEqual(await paid.json(), { paid: true, payer: PAYER_ADDRESS, amount: '5000' });
  const settlement = decodeX402Header<X402SettlementResponse>(paid.headers.get('payment-response')!);
  assert.equal(settlement.success, true);
  assert.equal(settlement.payer, PAYER_ADDRESS);
  assert.equal(facilitator.settlements.length, 1);

  // Replaying the same signed payload does not execute again.
  const replay = await fetch(url, {
    headers: { 'payment-signature': prepared.headers['PAYMENT-SIGNATURE'] },
  });
  assert.equal(replay.status, 402);
  assert.equal(decodeX402Header<X402PaymentRequiredV2>(replay.headers.get('payment-required')!).error, 'invalid_transaction_state');
  assert.equal(facilitator.settlements.length, 1);
});

test('createX402ResourceHandler returns 402 with PAYMENT-RESPONSE when settlement fails', async (t) => {
  const facilitator = new MockFacilitator({
    now: () => fixedNow(),
    settleFailure: { errorReason: 'settlement_pending', transaction: TX_HASH },
  });
  const handler = createX402ResourceHandler({
    challenge: challenge(),
    facilitator,
    handler: () => Response.json({ secret: 'must-not-leak' }),
  });
  const server = createServer((req, res) => {
    void handler(req, res);
  });
  const port = await listen(server);
  t.after(() => close(server));
  const url = `http://127.0.0.1:${port}/paid-data`;

  const ledger = new X402Ledger({ privateKey: PAYER_KEY, now: () => fixedNow() });
  const prepared = await ledger.prepare(parseX402PaymentRequired(challenge())!);
  const response = await fetch(url, {
    headers: { 'payment-signature': prepared.headers['PAYMENT-SIGNATURE'] },
  });
  assert.equal(response.status, 402);
  const body = await response.json();
  assert.equal(body.error, 'settlement_pending');
  assert.equal(JSON.stringify(body).includes('must-not-leak'), false);
  const settlement = decodeX402Header<X402SettlementResponse>(response.headers.get('payment-response')!);
  assert.equal(settlement.success, false);
  assert.equal(settlement.transaction, TX_HASH);
});
