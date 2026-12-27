/**
 * x402 facilitator clients and a paid-resource helper.
 *
 * - `HttpFacilitator` talks to a remote facilitator (`/verify`, `/settle`,
 *   `/supported`), for example https://x402.org/facilitator on testnet.
 * - `MockFacilitator` validates EIP-3009 signatures and settlement rules
 *   locally so tests and demos need no chain.
 * - `createX402ResourceHandler` wraps a request handler in the x402 v2
 *   `authorization` flow: challenge → verify → execute → settle → respond.
 */
import type { IncomingMessage, ServerResponse } from 'node:http';
import {
  chainIdFromNetwork,
  encodeX402Header,
  type Eip3009Payload,
  type X402PaymentPayloadV2,
  type X402PaymentRequiredV2,
  type X402PaymentRequirementV2,
  type X402SettlementResponse,
  type X402SupportedResponse,
  type X402VerifyResponse,
} from './x402.ts';
import { eip3009TypedData, recoverTypedDataAddress } from './eip712.ts';
import { isAddress, sameAddress } from './secp256k1.ts';
import { keccak256, toHex } from './keccak.ts';

export class FacilitatorError extends Error {
  code: string;
  status?: number;

  constructor(code: string, message: string, status?: number) {
    super(message);
    this.name = 'FacilitatorError';
    this.code = code;
    this.status = status;
  }
}

export interface X402Facilitator {
  verify(
    paymentPayload: X402PaymentPayloadV2,
    paymentRequirements: X402PaymentRequirementV2,
  ): Promise<X402VerifyResponse>;
  settle(
    paymentPayload: X402PaymentPayloadV2,
    paymentRequirements: X402PaymentRequirementV2,
  ): Promise<X402SettlementResponse>;
  supported?(): Promise<X402SupportedResponse>;
}

export interface HttpFacilitatorOptions {
  /** Base URL, e.g. `https://x402.org/facilitator`. */
  baseUrl: string;
  fetchImpl?: typeof fetch;
  headers?: Record<string, string>;
  timeoutMs?: number;
}

/** Standard HTTP facilitator client (POST /verify, POST /settle, GET /supported). */
export class HttpFacilitator implements X402Facilitator {
  baseUrl: string;
  fetchImpl: typeof fetch;
  headers: Record<string, string>;
  timeoutMs: number;

  constructor(options: HttpFacilitatorOptions) {
    this.baseUrl = options.baseUrl.replace(/\/+$/, '');
    this.fetchImpl = options.fetchImpl ?? fetch;
    this.headers = options.headers ?? {};
    this.timeoutMs = options.timeoutMs ?? 30_000;
  }

  private async post(
    path: string,
    paymentPayload: X402PaymentPayloadV2,
    paymentRequirements: X402PaymentRequirementV2,
  ): Promise<unknown> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    if (typeof timer.unref === 'function') timer.unref();
    let response: Response;
    try {
      response = await this.fetchImpl(`${this.baseUrl}${path}`, {
        method: 'POST',
        headers: { 'content-type': 'application/json', ...this.headers },
        body: JSON.stringify({
          x402Version: 2,
          paymentPayload,
          paymentRequirements,
        }),
        signal: controller.signal,
      });
    } catch (error) {
      throw new FacilitatorError(
        'facilitator_unreachable',
        `Facilitator ${path} failed: ${error instanceof Error ? error.message : String(error)}`,
      );
    } finally {
      clearTimeout(timer);
    }
    const text = await response.text();
    if (!response.ok) {
      throw new FacilitatorError(
        'facilitator_http_error',
        `Facilitator ${path} returned HTTP ${response.status}: ${text.slice(0, 200)}`,
        response.status,
      );
    }
    try {
      return JSON.parse(text) as unknown;
    } catch {
      throw new FacilitatorError('facilitator_invalid_response', `Facilitator ${path} returned non-JSON`);
    }
  }

  async verify(
    paymentPayload: X402PaymentPayloadV2,
    paymentRequirements: X402PaymentRequirementV2,
  ): Promise<X402VerifyResponse> {
    const result = await this.post('/verify', paymentPayload, paymentRequirements);
    if (!result || typeof result !== 'object' || typeof (result as X402VerifyResponse).isValid !== 'boolean') {
      throw new FacilitatorError('facilitator_invalid_response', 'Facilitator /verify response is missing isValid');
    }
    return result as X402VerifyResponse;
  }

  async settle(
    paymentPayload: X402PaymentPayloadV2,
    paymentRequirements: X402PaymentRequirementV2,
  ): Promise<X402SettlementResponse> {
    const result = await this.post('/settle', paymentPayload, paymentRequirements);
    if (
      !result ||
      typeof result !== 'object' ||
      typeof (result as X402SettlementResponse).success !== 'boolean' ||
      typeof (result as X402SettlementResponse).transaction !== 'string' ||
      typeof (result as X402SettlementResponse).network !== 'string'
    ) {
      throw new FacilitatorError(
        'facilitator_invalid_response',
        'Facilitator /settle response is missing success, transaction, or network',
      );
    }
    return result as X402SettlementResponse;
  }

  async supported(): Promise<X402SupportedResponse> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    if (typeof timer.unref === 'function') timer.unref();
    let response: Response;
    try {
      response = await this.fetchImpl(`${this.baseUrl}/supported`, {
        headers: this.headers,
        signal: controller.signal,
      });
    } catch (error) {
      throw new FacilitatorError(
        'facilitator_unreachable',
        `Facilitator /supported failed: ${error instanceof Error ? error.message : String(error)}`,
      );
    } finally {
      clearTimeout(timer);
    }
    if (!response.ok) {
      throw new FacilitatorError(
        'facilitator_http_error',
        `Facilitator /supported returned HTTP ${response.status}`,
        response.status,
      );
    }
    const result = (await response.json()) as unknown;
    if (!result || typeof result !== 'object' || !Array.isArray((result as X402SupportedResponse).kinds)) {
      throw new FacilitatorError('facilitator_invalid_response', 'Facilitator /supported response is missing kinds');
    }
    return result as X402SupportedResponse;
  }
}

export interface MockFacilitatorOptions {
  /** Injectable clock returning unix seconds. */
  now?: () => number;
  /** Optional network allowlist, e.g. `eip155:84532`. */
  network?: string;
  /**
   * Optional payer balances in atomic units. Keys are matched
   * case-insensitively. When provided, verify and settle enforce them and
   * settle moves funds from payer to payTo.
   */
  balances?: Map<string, bigint> | Record<string, string | number | bigint>;
  /**
   * Force every settle call to return a failure. Use
   * `{ errorReason: 'settlement_pending', transaction: '0x...' }` to simulate
   * a broadcast transaction whose confirmation could not be established.
   */
  settleFailure?: { errorReason: string; errorMessage?: string; transaction?: string };
}

interface ValidationSuccess {
  isValid: true;
  payer: string;
  authorization: Eip3009Payload['authorization'];
  chainId: number;
  extraName: string;
  extraVersion: string;
}

interface ValidationFailure {
  isValid: false;
  invalidReason: string;
  invalidMessage?: string;
  payer?: string;
}

type ValidationResult = ValidationSuccess | ValidationFailure;

const ADDRESS_RE = /^0x[0-9a-fA-F]{40}$/;
const NONCE_RE = /^0x[0-9a-fA-F]{64}$/;
const SIGNATURE_RE = /^0x[0-9a-fA-F]{130}$/;
const UINT_RE = /^[0-9]+$/;

/**
 * In-memory facilitator used by tests and offline demos. It validates EIP-3009
 * authorizations the same way a real facilitator would: signature recovery,
 * recipient/value/amount match, validity window, unused nonce, and optional
 * balance. No chain is touched.
 */
export class MockFacilitator implements X402Facilitator {
  now: () => number;
  network?: string;
  usedNonces: Set<string> = new Set();
  balances?: Map<string, bigint>;
  settleFailure?: MockFacilitatorOptions['settleFailure'];
  settlements: Array<{ request: X402PaymentPayloadV2; response: X402SettlementResponse }> = [];

  constructor(options: MockFacilitatorOptions = {}) {
    this.now = options.now ?? (() => Math.floor(Date.now() / 1000));
    this.network = options.network;
    this.settleFailure = options.settleFailure;
    if (options.balances) {
      this.balances = new Map();
      const entries =
        options.balances instanceof Map
          ? Array.from(options.balances.entries())
          : Object.entries(options.balances);
      for (const [address, value] of entries) {
        this.balances.set(address.toLowerCase(), BigInt(value));
      }
    }
  }

  balanceOf(address: string): bigint {
    if (!this.balances) return 0n;
    return this.balances.get(address.toLowerCase()) ?? 0n;
  }

  private nonceKey(requirement: X402PaymentRequirementV2, nonce: string): string {
    return `${requirement.network.toLowerCase()}:${requirement.asset.toLowerCase()}:${nonce.toLowerCase()}`;
  }

  private validate(
    paymentPayload: X402PaymentPayloadV2,
    requirement: X402PaymentRequirementV2,
  ): ValidationResult {
    const fail = (invalidReason: string, invalidMessage?: string): ValidationFailure => ({
      isValid: false,
      invalidReason,
      ...(invalidMessage ? { invalidMessage } : {}),
    });

    if (!paymentPayload || typeof paymentPayload !== 'object' || paymentPayload.x402Version !== 2) {
      return fail('invalid_x402_version', 'Payment payload must be x402 v2');
    }
    if (!requirement || typeof requirement !== 'object') {
      return fail('invalid_payment_requirements', 'Payment requirements are missing');
    }
    if (requirement.scheme !== 'exact') {
      return fail('invalid_scheme', `Unsupported scheme: ${String(requirement.scheme)}`);
    }
    const chainId = chainIdFromNetwork(requirement.network);
    if (chainId === null) {
      return fail('invalid_network', `Unsupported network: ${String(requirement.network)}`);
    }
    if (this.network && requirement.network !== this.network) {
      return fail('invalid_network', `Facilitator does not support ${requirement.network}`);
    }
    if (!isAddress(requirement.asset ?? '') || !isAddress(requirement.payTo ?? '')) {
      return fail('invalid_payment_requirements', 'asset and payTo must be EVM addresses');
    }
    if (typeof requirement.amount !== 'string' || !UINT_RE.test(requirement.amount) || BigInt(requirement.amount) <= 0n) {
      return fail('invalid_payment_requirements', 'amount must be a positive atomic integer string');
    }
    const extra = requirement.extra ?? {};
    const transferMethod = extra.assetTransferMethod;
    if (transferMethod !== undefined && transferMethod !== 'eip3009') {
      return fail('invalid_payment_requirements', `Unsupported assetTransferMethod: ${String(transferMethod)}`);
    }
    const flow = extra.paymentFlow;
    if (flow !== undefined && flow !== 'authorization') {
      return fail('invalid_payment_requirements', `Unsupported paymentFlow: ${String(flow)}`);
    }
    if (typeof extra.name !== 'string' || extra.name.length === 0) {
      return fail('invalid_payment_requirements', 'extra.name is required for EIP-3009');
    }
    if (typeof extra.version !== 'string' && typeof extra.version !== 'number') {
      return fail('invalid_payment_requirements', 'extra.version is required for EIP-3009');
    }

    const accepted = paymentPayload.accepted;
    if (!accepted || typeof accepted !== 'object') {
      return fail('invalid_payload', 'Payment payload is missing accepted requirements');
    }
    if (
      accepted.scheme !== requirement.scheme ||
      accepted.network !== requirement.network ||
      accepted.amount !== requirement.amount ||
      !sameAddress(String(accepted.asset ?? ''), requirement.asset) ||
      !sameAddress(String(accepted.payTo ?? ''), requirement.payTo)
    ) {
      return fail('invalid_payload', 'Accepted payment requirements do not match the challenge');
    }

    const inner = paymentPayload.payload;
    if (!inner || typeof inner !== 'object' || !inner.authorization || typeof inner.signature !== 'string') {
      return fail('invalid_payload', 'Payment payload is missing payload.signature or payload.authorization');
    }
    const authorization = inner.authorization;
    const payer = typeof authorization.from === 'string' ? authorization.from : undefined;
    if (
      !ADDRESS_RE.test(authorization.from ?? '') ||
      !ADDRESS_RE.test(authorization.to ?? '')
    ) {
      return { ...fail('invalid_payload', 'authorization.from/to must be EVM addresses'), ...(payer ? { payer } : {}) };
    }
    if (!UINT_RE.test(authorization.value ?? '')) {
      return fail('invalid_payload', 'authorization.value must be an integer string');
    }
    if (!UINT_RE.test(authorization.validAfter ?? '') || !UINT_RE.test(authorization.validBefore ?? '')) {
      return fail('invalid_payload', 'authorization validAfter/validBefore must be integer strings');
    }
    if (!NONCE_RE.test(authorization.nonce ?? '')) {
      return fail('invalid_payload', 'authorization.nonce must be 32-byte hex');
    }
    if (!SIGNATURE_RE.test(inner.signature)) {
      return fail('invalid_exact_evm_payload_signature', 'signature must be a 65-byte hex string');
    }

    const now = this.now();
    const validAfter = BigInt(authorization.validAfter);
    const validBefore = BigInt(authorization.validBefore);
    if (BigInt(now) < validAfter) {
      return fail('invalid_exact_evm_payload_authorization_valid_after', 'Authorization is not yet valid');
    }
    if (BigInt(now) >= validBefore) {
      return fail('invalid_exact_evm_payload_authorization_valid_before', 'Authorization has expired');
    }
    if (authorization.value !== requirement.amount) {
      return fail('invalid_exact_evm_payload_authorization_value_mismatch', 'Authorization value does not match amount');
    }
    if (!sameAddress(authorization.to, requirement.payTo)) {
      return fail('invalid_exact_evm_payload_recipient_mismatch', 'Authorization recipient does not match payTo');
    }

    const extraName = extra.name;
    const extraVersion = String(extra.version);
    try {
      const typedData = eip3009TypedData(
        {
          name: extraName,
          version: extraVersion,
          chainId,
          verifyingContract: requirement.asset,
        },
        authorization,
      );
      const recovered = recoverTypedDataAddress(typedData, inner.signature);
      if (!sameAddress(recovered, authorization.from)) {
        return fail('invalid_exact_evm_payload_signature', 'Signature does not recover to authorization.from');
      }
    } catch (error) {
      return fail(
        'invalid_exact_evm_payload_signature',
        `Signature verification failed: ${error instanceof Error ? error.message : String(error)}`,
      );
    }

    if (this.usedNonces.has(this.nonceKey(requirement, authorization.nonce))) {
      return fail('invalid_transaction_state', 'Authorization nonce has already been used');
    }
    if (this.balances) {
      const available = this.balanceOf(authorization.from);
      if (available < BigInt(authorization.value)) {
        return fail('insufficient_funds', 'Payer balance is insufficient');
      }
    }

    return {
      isValid: true,
      payer: authorization.from,
      authorization,
      chainId,
      extraName,
      extraVersion,
    };
  }

  async verify(
    paymentPayload: X402PaymentPayloadV2,
    paymentRequirements: X402PaymentRequirementV2,
  ): Promise<X402VerifyResponse> {
    const result = this.validate(paymentPayload, paymentRequirements);
    if (result.isValid) {
      return { isValid: true, payer: result.payer };
    }
    return {
      isValid: false,
      invalidReason: result.invalidReason,
      ...(result.invalidMessage ? { invalidMessage: result.invalidMessage } : {}),
      ...(result.payer ? { payer: result.payer } : {}),
    };
  }

  async settle(
    paymentPayload: X402PaymentPayloadV2,
    paymentRequirements: X402PaymentRequirementV2,
  ): Promise<X402SettlementResponse> {
    const result = this.validate(paymentPayload, paymentRequirements);
    if (!result.isValid) {
      return {
        success: false,
        errorReason: result.invalidReason,
        ...(result.invalidMessage ? { errorMessage: result.invalidMessage } : {}),
        transaction: '',
        network: paymentRequirements.network,
        ...(result.payer ? { payer: result.payer } : {}),
      };
    }

    const transactionHash = (): string =>
      `0x${toHex(
        keccak256(
          new TextEncoder().encode(
            `${paymentRequirements.network}:${result.authorization.from.toLowerCase()}:${
              result.authorization.to.toLowerCase()
            }:${result.authorization.value}:${result.authorization.nonce.toLowerCase()}`,
          ),
        ),
      )}`;

    if (this.settleFailure) {
      const pending = this.settleFailure.errorReason === 'settlement_pending';
      const response: X402SettlementResponse = {
        success: false,
        errorReason: this.settleFailure.errorReason,
        ...(this.settleFailure.errorMessage ? { errorMessage: this.settleFailure.errorMessage } : {}),
        transaction: this.settleFailure.transaction ?? (pending ? transactionHash() : ''),
        network: paymentRequirements.network,
        payer: result.authorization.from,
      };
      this.settlements.push({ request: paymentPayload, response });
      return response;
    }

    const key = this.nonceKey(paymentRequirements, result.authorization.nonce);
    this.usedNonces.add(key);
    if (this.balances) {
      const amount = BigInt(result.authorization.value);
      const fromKey = result.authorization.from.toLowerCase();
      const toKey = result.authorization.to.toLowerCase();
      this.balances.set(fromKey, (this.balances.get(fromKey) ?? 0n) - amount);
      this.balances.set(toKey, (this.balances.get(toKey) ?? 0n) + amount);
    }
    const response: X402SettlementResponse = {
      success: true,
      transaction: transactionHash(),
      network: paymentRequirements.network,
      payer: result.authorization.from,
      amount: paymentRequirements.amount,
    };
    this.settlements.push({ request: paymentPayload, response });
    return response;
  }
}

export interface X402ResourceContext {
  payer?: string;
  paymentPayload: X402PaymentPayloadV2;
  requirement: X402PaymentRequirementV2;
}

export interface X402ResourceOptions {
  /** Static challenge or builder for each unpaid request. */
  challenge: X402PaymentRequiredV2 | ((req: IncomingMessage) => X402PaymentRequiredV2 | Promise<X402PaymentRequiredV2>);
  facilitator: X402Facilitator;
  /**
   * Produce the paid response. The handler runs after verification and before
   * settlement, per the x402 `authorization` flow.
   */
  handler: (req: IncomingMessage, context: X402ResourceContext) => Response | Promise<Response>;
  /** Pick which accepts[] entry to verify against; defaults to matching payload.accepted. */
  selectRequirement?: (
    req: IncomingMessage,
    payload: X402PaymentPayloadV2,
    challenge: X402PaymentRequiredV2,
  ) => X402PaymentRequirementV2 | undefined;
  /** When set, adds CORS headers including expose/allow for x402 headers. */
  corsOrigin?: string;
}

function corsHeaders(origin: string | undefined): Record<string, string> {
  if (!origin) return {};
  return {
    'access-control-allow-origin': origin,
    'access-control-expose-headers': 'PAYMENT-REQUIRED, PAYMENT-RESPONSE',
    vary: 'Origin',
  };
}

function sameRequirement(a: X402PaymentRequirementV2, b: X402PaymentRequirementV2): boolean {
  return (
    a.scheme === b.scheme &&
    a.network === b.network &&
    a.amount === b.amount &&
    sameAddress(a.asset, b.asset) &&
    sameAddress(a.payTo, b.payTo)
  );
}

function sendBytes(
  res: ServerResponse,
  status: number,
  headers: Record<string, string>,
  body: Uint8Array | string,
): void {
  const payload = typeof body === 'string' ? Buffer.from(body, 'utf8') : Buffer.from(body);
  res.writeHead(status, {
    'content-length': String(payload.length),
    ...headers,
  });
  res.end(payload);
}

function sendJson(res: ServerResponse, status: number, payload: unknown, headers: Record<string, string> = {}): void {
  sendBytes(res, status, { 'content-type': 'application/json', ...headers }, JSON.stringify(payload));
}

/**
 * Create a Node request handler that protects a resource with x402 v2.
 * Unpaid requests get a 402 + `PAYMENT-REQUIRED`; paid requests are verified,
 * executed, settled, and returned with a `PAYMENT-RESPONSE` header.
 */
export function createX402ResourceHandler(
  options: X402ResourceOptions,
): (req: IncomingMessage, res: ServerResponse) => Promise<void> {
  const cors = () => corsHeaders(options.corsOrigin);

  return async (req: IncomingMessage, res: ServerResponse): Promise<void> => {
    try {
      if ((req.method ?? 'GET').toUpperCase() === 'OPTIONS') {
        const headers: Record<string, string> = {
          ...cors(),
          'access-control-allow-methods': 'GET, POST, PUT, PATCH, DELETE, OPTIONS',
          'access-control-allow-headers': 'content-type, payment-signature',
          'access-control-max-age': '600',
        };
        res.writeHead(204, headers);
        res.end();
        return;
      }

      const challenge =
        typeof options.challenge === 'function' ? await options.challenge(req) : options.challenge;
      const challengeHeader = encodeX402Header(challenge);

      const rawSignature = req.headers['payment-signature'];
      const signatureHeader = Array.isArray(rawSignature) ? rawSignature[0] : rawSignature;
      if (!signatureHeader) {
        sendJson(
          res,
          402,
          { error: challenge.error ?? 'payment_required' },
          { ...cors(), 'payment-required': challengeHeader },
        );
        return;
      }

      let paymentPayload: X402PaymentPayloadV2;
      try {
        const normalized = signatureHeader.trim().replace(/-/g, '+').replace(/_/g, '/');
        paymentPayload = JSON.parse(Buffer.from(normalized, 'base64').toString('utf8')) as X402PaymentPayloadV2;
      } catch {
        sendJson(res, 400, { error: 'invalid_payment_signature' }, cors());
        return;
      }
      if (
        !paymentPayload ||
        typeof paymentPayload !== 'object' ||
        paymentPayload.x402Version !== 2 ||
        !paymentPayload.accepted
      ) {
        sendJson(res, 400, { error: 'invalid_payment_signature' }, cors());
        return;
      }

      const requirement =
        options.selectRequirement?.(req, paymentPayload, challenge) ??
        challenge.accepts.find((entry) => sameRequirement(entry, paymentPayload.accepted)) ??
        challenge.accepts[0];
      if (!requirement) {
        sendJson(res, 500, { error: 'missing_payment_requirements' }, cors());
        return;
      }

      let verification: X402VerifyResponse;
      try {
        verification = await options.facilitator.verify(paymentPayload, requirement);
      } catch (error) {
        sendJson(
          res,
          502,
          { error: 'facilitator_error', message: error instanceof Error ? error.message : String(error) },
          cors(),
        );
        return;
      }
      if (!verification.isValid) {
        const reason = verification.invalidReason ?? 'invalid_payment';
        const rejectedChallenge: X402PaymentRequiredV2 = { ...challenge, error: reason };
        sendJson(
          res,
          402,
          {
            error: reason,
            ...(verification.invalidMessage ? { message: verification.invalidMessage } : {}),
          },
          { ...cors(), 'payment-required': encodeX402Header(rejectedChallenge) },
        );
        return;
      }

      let resourceResponse: Response;
      try {
        resourceResponse = await options.handler(req, {
          payer: verification.payer,
          paymentPayload,
          requirement,
        });
      } catch (error) {
        sendJson(
          res,
          500,
          { error: 'resource_error', message: error instanceof Error ? error.message : String(error) },
          cors(),
        );
        return;
      }

      let settlement: X402SettlementResponse;
      try {
        settlement = await options.facilitator.settle(paymentPayload, requirement);
      } catch (error) {
        sendJson(
          res,
          502,
          { error: 'settlement_error', message: error instanceof Error ? error.message : String(error) },
          cors(),
        );
        return;
      }

      const settlementHeader = encodeX402Header(settlement);
      if (!settlement.success) {
        const errorChallenge: X402PaymentRequiredV2 = {
          ...challenge,
          error: settlement.errorReason ?? 'settlement_failed',
        };
        sendJson(
          res,
          402,
          {
            error: settlement.errorReason ?? 'settlement_failed',
            ...(settlement.errorMessage ? { message: settlement.errorMessage } : {}),
          },
          {
            ...cors(),
            'payment-required': encodeX402Header(errorChallenge),
            'payment-response': settlementHeader,
          },
        );
        return;
      }

      const responseHeaders: Record<string, string> = { ...cors() };
      resourceResponse.headers.forEach((value, name) => {
        const lower = name.toLowerCase();
        if (lower === 'content-length' || lower === 'transfer-encoding' || lower === 'connection') return;
        if (lower.startsWith('access-control-')) return;
        responseHeaders[lower] = value;
      });
      if (!responseHeaders['content-type']) {
        responseHeaders['content-type'] = 'application/octet-stream';
      }
      responseHeaders['payment-response'] = settlementHeader;
      const body = new Uint8Array(await resourceResponse.arrayBuffer());
      sendBytes(res, resourceResponse.status, responseHeaders, body);
    } catch (error) {
      if (!res.headersSent) {
        sendJson(
          res,
          500,
          { error: 'internal_error', message: error instanceof Error ? error.message : String(error) },
        );
      } else {
        res.end();
      }
    }
  };
}
