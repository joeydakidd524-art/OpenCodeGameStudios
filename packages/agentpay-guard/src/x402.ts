/**
 * x402 v2 protocol types, HTTP header codecs, and an x402 LedgerAdapter.
 *
 * The adapter constructs EIP-3009 `transferWithAuthorization` payments for
 * EVM `exact` requirements. It is deferred: the proxy first sends the signed
 * payment to the resource server, and only records the settlement after the
 * server returns its `PAYMENT-RESPONSE` proving the authorization was
 * submitted on-chain. Nothing is settled by this package itself.
 */
import { randomBytes } from 'node:crypto';
import type { PaymentTerms } from './policy.ts';
import {
  LedgerError,
  type DeferredLedgerAdapter,
  type PreparedPayment,
  type Settlement,
} from './ledger.ts';
import { eip3009TypedData, signTypedData } from './eip712.ts';
import { addressFromPrivateKey, isAddress, sameAddress } from './secp256k1.ts';

export interface X402ResourceInfo {
  url: string;
  description?: string;
  mimeType?: string;
  serviceName?: string;
  tags?: string[];
  iconUrl?: string;
}

export interface X402PaymentRequirementV2 {
  scheme: string;
  network: string;
  /** Atomic units, decimal string. */
  amount: string;
  asset: string;
  payTo: string;
  maxTimeoutSeconds: number;
  extra?: Record<string, unknown>;
}

export interface X402PaymentRequiredV2 {
  x402Version: 2;
  error?: string;
  resource: X402ResourceInfo;
  accepts: X402PaymentRequirementV2[];
  extensions?: Record<string, unknown>;
}

export interface X402Authorization {
  from: string;
  to: string;
  value: string;
  validAfter: string;
  validBefore: string;
  nonce: string;
}

export interface Eip3009Payload {
  signature: string;
  authorization: X402Authorization;
}

export interface X402PaymentPayloadV2 {
  x402Version: 2;
  resource?: X402ResourceInfo;
  accepted: X402PaymentRequirementV2;
  payload: Eip3009Payload;
  extensions?: Record<string, unknown>;
}

export interface X402SettlementResponse {
  success: boolean;
  errorReason?: string;
  errorMessage?: string;
  transaction: string;
  network: string;
  payer?: string;
  amount?: string;
  extensions?: Record<string, unknown>;
}

export interface X402VerifyResponse {
  isValid: boolean;
  invalidReason?: string;
  invalidMessage?: string;
  payer?: string;
  extensions?: Record<string, unknown>;
  extra?: Record<string, unknown>;
}

export interface X402SupportedResponse {
  kinds: Array<{
    x402Version: number;
    scheme: string;
    network: string;
    extra?: Record<string, unknown>;
  }>;
  extensions: string[];
  signers: Record<string, string[]>;
}

/** Parsed x402 context attached to PaymentTerms by the proxy. */
export interface X402PaymentContext {
  required: X402PaymentRequiredV2;
  requirement: X402PaymentRequirementV2;
  index: number;
}

/** Encode an x402 header value (canonical Base64 JSON). */
export function encodeX402Header(value: unknown): string {
  return Buffer.from(JSON.stringify(value), 'utf8').toString('base64');
}

/** Decode an x402 header value (accepts Base64 and Base64url, padded or not). */
export function decodeX402Header<T = unknown>(header: string): T {
  const normalized = header.trim().replace(/-/g, '+').replace(/_/g, '/');
  return JSON.parse(Buffer.from(normalized, 'base64').toString('utf8')) as T;
}

export function isX402PaymentRequired(value: unknown): value is X402PaymentRequiredV2 {
  if (!value || typeof value !== 'object') return false;
  const record = value as Record<string, unknown>;
  return record.x402Version === 2 && Array.isArray(record.accepts);
}

function parseAtomicAmount(value: unknown): number | null {
  if (typeof value !== 'string' || !/^[0-9]+$/.test(value)) return null;
  let atomic: bigint;
  try {
    atomic = BigInt(value);
  } catch {
    return null;
  }
  if (atomic <= 0n || atomic > BigInt(Number.MAX_SAFE_INTEGER)) return null;
  return Number(atomic);
}

export interface ParseX402Options {
  /** Choose an accepts[] entry; return undefined to let the parser try all. */
  selectRequirement?: (required: X402PaymentRequiredV2) => number | undefined;
}

/**
 * Validate an x402 v2 PaymentRequired object and normalize one accepts[]
 * entry into rail-agnostic PaymentTerms (with raw context under `x402`).
 *
 * Policy merchant matching for x402 uses the `payTo` address verbatim.
 */
export function parseX402PaymentRequired(
  value: unknown,
  options: ParseX402Options = {},
): PaymentTerms | null {
  if (!isX402PaymentRequired(value)) return null;
  const required = value;
  const resource = required.resource;
  if (
    !resource ||
    typeof resource !== 'object' ||
    typeof resource.url !== 'string' ||
    resource.url.length === 0
  ) {
    return null;
  }

  const attempt = (raw: unknown, index: number): PaymentTerms | null => {
    if (!raw || typeof raw !== 'object') return null;
    const requirement = raw as X402PaymentRequirementV2;
    if (typeof requirement.scheme !== 'string' || requirement.scheme.length === 0) return null;
    if (typeof requirement.network !== 'string' || requirement.network.length === 0) return null;
    if (typeof requirement.asset !== 'string' || requirement.asset.length === 0) return null;
    if (typeof requirement.payTo !== 'string' || requirement.payTo.length === 0) return null;
    if (
      typeof requirement.maxTimeoutSeconds !== 'number' ||
      !Number.isFinite(requirement.maxTimeoutSeconds) ||
      requirement.maxTimeoutSeconds <= 0
    ) {
      return null;
    }
    if (requirement.extra !== undefined && (typeof requirement.extra !== 'object' || requirement.extra === null)) {
      return null;
    }
    const amount = parseAtomicAmount(requirement.amount);
    if (amount === null) return null;
    return {
      merchant: requirement.payTo,
      resource: resource.url,
      amount,
      asset: requirement.asset,
      network: requirement.network,
      payTo: requirement.payTo,
      scheme: requirement.scheme,
      x402: { required, requirement, index },
    };
  };

  if (options.selectRequirement) {
    const index = options.selectRequirement(required);
    if (index === undefined || !Number.isInteger(index) || index < 0 || index >= required.accepts.length) {
      return null;
    }
    return attempt(required.accepts[index], index);
  }
  for (let index = 0; index < required.accepts.length; index += 1) {
    const terms = attempt(required.accepts[index], index);
    if (terms) return terms;
  }
  return null;
}

export interface X402LedgerOptions {
  /** Payer secp256k1 private key (0x-prefixed 32-byte hex). */
  privateKey: string;
  /** Optional CAIP-2 allowlist, e.g. `eip155:84532`. */
  network?: string;
  /** Injectable clock returning unix seconds (tests). */
  now?: () => number;
  /** Optional cap on authorization lifetime; defaults to maxTimeoutSeconds. */
  validitySeconds?: number;
}

/** Parse `eip155:<chainId>` into a numeric chain id, or null. */
export function chainIdFromNetwork(network: string): number | null {
  const match = /^eip155:(\d+)$/.exec(network);
  if (!match) return null;
  const chainId = Number(match[1]);
  if (!Number.isSafeInteger(chainId) || chainId <= 0) return null;
  return chainId;
}

/**
 * Pure x402 EIP-3009 signer. Given PaymentTerms produced by
 * parseX402PaymentRequired, signs an authorization and returns the
 * PAYMENT-SIGNATURE header plus a settle callback that reads the resource
 * server's PAYMENT-RESPONSE.
 */
export class X402Ledger implements DeferredLedgerAdapter {
  readonly rail = 'x402';
  readonly address: string;
  private privateKey: string;
  network?: string;
  now: () => number;
  validitySeconds?: number;

  constructor(options: X402LedgerOptions) {
    // Validate the key eagerly so misconfiguration fails at startup.
    this.address = addressFromPrivateKey(options.privateKey);
    this.privateKey = options.privateKey;
    this.network = options.network;
    this.now = options.now ?? (() => Math.floor(Date.now() / 1000));
    this.validitySeconds = options.validitySeconds;
  }

  async prepare(terms: PaymentTerms): Promise<PreparedPayment> {
    const context = terms.x402;
    if (!context) {
      throw new LedgerError('unsupported_terms', 'x402 payment requires an x402 PaymentRequired challenge');
    }
    const requirement = context.requirement;
    if (requirement.scheme !== 'exact') {
      throw new LedgerError('unsupported_scheme', `Unsupported x402 scheme: ${requirement.scheme}`);
    }
    if (this.network !== undefined && requirement.network !== this.network) {
      throw new LedgerError('network_not_supported', `Requirement network ${requirement.network} is not accepted`);
    }
    const chainId = chainIdFromNetwork(requirement.network);
    if (chainId === null) {
      throw new LedgerError('network_not_supported', `Only eip155 networks are supported: ${requirement.network}`);
    }
    const extra = requirement.extra ?? {};
    const transferMethod = extra.assetTransferMethod;
    if (transferMethod !== undefined && transferMethod !== 'eip3009') {
      throw new LedgerError(
        'unsupported_payment_method',
        `Unsupported x402 assetTransferMethod: ${String(transferMethod)}`,
      );
    }
    const flow = extra.paymentFlow;
    if (flow !== undefined && flow !== 'authorization') {
      throw new LedgerError('unsupported_payment_flow', `Unsupported x402 paymentFlow: ${String(flow)}`);
    }
    const tokenName = extra.name;
    const tokenVersion = extra.version;
    if (typeof tokenName !== 'string' || tokenName.length === 0) {
      throw new LedgerError('invalid_payment_requirements', 'x402 requirement extra.name is required for EIP-3009');
    }
    if (typeof tokenVersion !== 'string' && typeof tokenVersion !== 'number') {
      throw new LedgerError('invalid_payment_requirements', 'x402 requirement extra.version is required for EIP-3009');
    }
    if (!isAddress(requirement.asset) || !isAddress(requirement.payTo)) {
      throw new LedgerError('invalid_payment_requirements', 'x402 asset and payTo must be EVM addresses');
    }
    if (requirement.amount !== String(terms.amount)) {
      throw new LedgerError('invalid_payment_requirements', 'x402 amount does not match normalized terms');
    }

    const nowSeconds = this.now();
    const maxTimeout = Math.floor(requirement.maxTimeoutSeconds);
    let lifetime = maxTimeout;
    if (this.validitySeconds !== undefined) {
      lifetime = Math.min(lifetime, Math.floor(this.validitySeconds));
    }
    if (lifetime <= 0) {
      throw new LedgerError('invalid_payment_requirements', 'Authorization lifetime must be positive');
    }
    const authorization: X402Authorization = {
      from: this.address,
      to: requirement.payTo,
      value: requirement.amount,
      validAfter: '0',
      validBefore: String(nowSeconds + lifetime),
      nonce: `0x${randomBytes(32).toString('hex')}`,
    };
    const typedData = eip3009TypedData(
      {
        name: tokenName,
        version: String(tokenVersion),
        chainId,
        verifyingContract: requirement.asset,
      },
      authorization,
    );
    const signature = signTypedData(this.privateKey, typedData);
    const payload: X402PaymentPayloadV2 = {
      x402Version: 2,
      resource: context.required.resource,
      accepted: requirement,
      payload: { signature, authorization },
      ...(context.required.extensions ? { extensions: context.required.extensions } : {}),
    };
    const headerValue = encodeX402Header(payload);

    return {
      headers: { 'PAYMENT-SIGNATURE': headerValue },
      settle: async (response: Response): Promise<Settlement> => {
        const header = response.headers.get('payment-response');
        if (!header) {
          throw new LedgerError('missing_settlement_response', 'Resource server did not return PAYMENT-RESPONSE');
        }
        let settlement: X402SettlementResponse;
        try {
          settlement = decodeX402Header<X402SettlementResponse>(header);
        } catch {
          throw new LedgerError('invalid_settlement_response', 'PAYMENT-RESPONSE is not valid base64 JSON');
        }
        if (!settlement || typeof settlement !== 'object' || typeof settlement.success !== 'boolean') {
          throw new LedgerError('invalid_settlement_response', 'PAYMENT-RESPONSE is missing success');
        }
        // `settlement_pending` means the transaction was broadcast but the
        // facilitator could not confirm it yet. The tx hash is authoritative
        // enough to record the spend conservatively (pending: true) so the
        // budget cannot be overrun while the caller reconciles on-chain.
        const pending = !settlement.success && settlement.errorReason === 'settlement_pending';
        if (!settlement.success && !pending) {
          const reason = settlement.errorReason ?? 'settlement_failed';
          throw new LedgerError(reason, settlement.errorMessage ?? `x402 settlement failed: ${reason}`);
        }
        if (typeof settlement.transaction !== 'string' || settlement.transaction.length === 0) {
          throw new LedgerError('missing_transaction', 'PAYMENT-RESPONSE has no transaction hash');
        }
        if (settlement.network !== requirement.network) {
          throw new LedgerError('network_mismatch', 'Settlement network does not match payment requirement');
        }
        if (settlement.payer && settlement.payer.toLowerCase() !== this.address.toLowerCase()) {
          throw new LedgerError('payer_mismatch', 'Settlement payer does not match wallet address');
        }
        if (settlement.amount !== undefined) {
          if (typeof settlement.amount !== 'string' || settlement.amount !== requirement.amount) {
            throw new LedgerError(
              'amount_mismatch',
              `Settlement amount does not match requirement: ${String(settlement.amount)}`,
            );
          }
        }
        if (settlement.asset !== undefined) {
          if (typeof settlement.asset !== 'string' || !sameAddress(settlement.asset, requirement.asset)) {
            throw new LedgerError('asset_mismatch', 'Settlement asset does not match requirement');
          }
        }
        return {
          ref: settlement.transaction,
          rail: this.rail,
          amount: terms.amount,
          asset: terms.asset,
          ...(pending ? { pending: true } : {}),
        };
      },
      cancel: () => {
        // EIP-3009 authorization is never broadcast on cancel; it simply
        // expires at validBefore and the nonce stays unused.
      },
    };
  }
}
