import {
  createServer,
  type IncomingMessage,
  type Server,
  type ServerResponse,
} from 'node:http';
import { randomUUID } from 'node:crypto';
import { TokenError, verifyToken, type KeyLike } from './token.ts';
import { evaluatePolicy, type PaymentTerms } from './policy.ts';
import type { SpendStore } from './state.ts';
import type { LedgerAdapter } from './ledger.ts';
import type { ReceiptEntry, ReceiptLog } from './receipt.ts';
import type { ApprovalHandler } from './approval.ts';

export interface ProxyOptions {
  /** Base URL of the upstream paid service, e.g. http://127.0.0.1:4000 */
  upstreamBaseUrl: string;
  /** Issuer public key used to verify Spend Tokens. */
  publicKey: KeyLike;
  /** Required `aud` value for tokens accepted by this proxy. */
  scope: string;
  ledger: LedgerAdapter;
  spendStore: SpendStore;
  receiptLog: ReceiptLog;
  approvalHandler: ApprovalHandler;
  /** Injectable clock returning unix seconds (tests). */
  now?: () => number;
}

const STRIPPED_REQUEST_HEADERS = new Set([
  'x-spend-token',
  'payment-signature',
  'payment-response',
  'host',
  'connection',
  'content-length',
]);

/** Decode a `PAYMENT-REQUIRED` header (base64url JSON) into payment terms. */
export function parsePaymentRequired(header: string | null | undefined): PaymentTerms | null {
  if (!header) return null;
  try {
    const decoded = JSON.parse(Buffer.from(header, 'base64url').toString('utf8')) as unknown;
    if (!decoded || typeof decoded !== 'object') return null;
    const terms = decoded as Record<string, unknown>;
    if (typeof terms.merchant !== 'string' || terms.merchant.length === 0) return null;
    if (typeof terms.resource !== 'string' || terms.resource.length === 0) return null;
    if (typeof terms.asset !== 'string' || terms.asset.length === 0) return null;
    if (typeof terms.amount !== 'number' || !Number.isSafeInteger(terms.amount) || terms.amount <= 0) {
      return null;
    }
    return {
      merchant: terms.merchant,
      resource: terms.resource,
      amount: terms.amount,
      asset: terms.asset,
      ...(typeof terms.network === 'string' ? { network: terms.network } : {}),
      ...(typeof terms.payTo === 'string' ? { payTo: terms.payTo } : {}),
      ...(typeof terms.scheme === 'string' ? { scheme: terms.scheme } : {}),
    };
  } catch {
    return null;
  }
}

async function readBody(req: IncomingMessage): Promise<Buffer> {
  const chunks: Buffer[] = [];
  for await (const chunk of req) {
    chunks.push(typeof chunk === 'string' ? Buffer.from(chunk) : chunk);
  }
  return Buffer.concat(chunks);
}

function forwardHeaders(req: IncomingMessage, extra: Record<string, string> = {}): Record<string, string> {
  const headers: Record<string, string> = {};
  for (const [name, value] of Object.entries(req.headers)) {
    if (value === undefined) continue;
    if (STRIPPED_REQUEST_HEADERS.has(name.toLowerCase())) continue;
    headers[name] = Array.isArray(value) ? value.join(', ') : value;
  }
  return { ...headers, ...extra };
}

function sendJson(res: ServerResponse, status: number, payload: unknown): void {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    'content-type': 'application/json',
    'content-length': Buffer.byteLength(body),
  });
  res.end(body);
}

/**
 * Create the payment proxy server. The agent sends requests through this
 * proxy with an `x-spend-token` header. When the upstream replies 402 with
 * `PAYMENT-REQUIRED` terms, the proxy enforces policy, settles via the
 * LedgerAdapter, records a signed receipt, and retries with
 * `PAYMENT-SIGNATURE`.
 */
export function createPaymentProxy(options: ProxyOptions): Server {
  const now = options.now ?? (() => Math.floor(Date.now() / 1000));
  const upstreamBase = options.upstreamBaseUrl.replace(/\/+$/, '');

  async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
    const tokenHeader = req.headers['x-spend-token'];
    const token = Array.isArray(tokenHeader) ? tokenHeader[0] : tokenHeader;
    if (!token) {
      sendJson(res, 401, { decision: 'denied', reason: 'missing_token' });
      return;
    }

    const targetUrl = `${upstreamBase}${req.url ?? '/'}`;
    const body = await readBody(req);
    const baseForward: RequestInit = {
      method: req.method ?? 'GET',
      headers: forwardHeaders(req),
      ...(body.length > 0 ? { body } : {}),
    };

    const firstResponse = await fetch(targetUrl, baseForward);
    if (firstResponse.status !== 402) {
      await relayResponse(res, firstResponse);
      return;
    }

    const terms = parsePaymentRequired(firstResponse.headers.get('payment-required'));
    if (!terms) {
      sendJson(res, 502, { decision: 'denied', reason: 'invalid_payment_terms' });
      return;
    }

    const logDenied = (entry: {
      agent: string;
      nonce: string;
      reason: string;
    }): ReceiptEntry =>
      options.receiptLog.append({
        agent: entry.agent,
        token_nonce: entry.nonce,
        merchant: terms.merchant,
        resource: terms.resource,
        amount: terms.amount,
        asset: terms.asset,
        rail: options.ledger.rail,
        settlement_ref: null,
        policy_decision: 'denied',
        denied_reason: entry.reason,
        issued_at: now(),
      });

    let claims;
    try {
      claims = verifyToken(token, options.publicKey);
    } catch (error) {
      const reason = error instanceof TokenError ? error.code : 'invalid_token';
      logDenied({ agent: 'unknown', nonce: 'unknown', reason });
      sendJson(res, 403, { decision: 'denied', reason });
      return;
    }

    const decision = evaluatePolicy(
      claims,
      terms,
      options.spendStore.view(claims.nonce),
      now(),
      options.scope,
    );
    if (decision.decision === 'denied') {
      logDenied({ agent: claims.sub, nonce: claims.nonce, reason: decision.reason });
      sendJson(res, 403, { decision: 'denied', reason: decision.reason });
      return;
    }

    const paymentId = randomUUID();
    const reservation = options.spendStore.tryReserve(claims.nonce, paymentId, terms.amount);
    if (!reservation.ok) {
      logDenied({ agent: claims.sub, nonce: claims.nonce, reason: reservation.reason });
      sendJson(res, 409, { decision: 'denied', reason: reservation.reason });
      return;
    }

    let policyDecision: 'allowed' | 'approved_by_human' = 'allowed';
    if (decision.decision === 'approval_required') {
      const approved = await options.approvalHandler.request({
        agent: claims.sub,
        claims,
        terms,
      });
      if (!approved) {
        options.spendStore.release(claims.nonce, paymentId);
        logDenied({ agent: claims.sub, nonce: claims.nonce, reason: 'approval_rejected' });
        sendJson(res, 403, { decision: 'denied', reason: 'approval_rejected' });
        return;
      }
      policyDecision = 'approved_by_human';
    }

    let settlement;
    try {
      settlement = await options.ledger.pay(terms);
    } catch (error) {
      options.spendStore.release(claims.nonce, paymentId);
      const reason =
        error && typeof error === 'object' && 'code' in error && typeof error.code === 'string'
          ? error.code
          : 'settlement_failed';
      logDenied({ agent: claims.sub, nonce: claims.nonce, reason });
      sendJson(res, 502, { decision: 'denied', reason });
      return;
    }

    const receipt = options.receiptLog.append({
      agent: claims.sub,
      token_nonce: claims.nonce,
      merchant: terms.merchant,
      resource: terms.resource,
      amount: terms.amount,
      asset: terms.asset,
      rail: settlement.rail,
      settlement_ref: settlement.ref,
      policy_decision: policyDecision,
      issued_at: now(),
    });
    options.spendStore.commit(claims.nonce, paymentId);

    const paymentProof = {
      payer: claims.sub,
      amount: terms.amount,
      asset: terms.asset,
      rail: settlement.rail,
      settlement_ref: settlement.ref,
      receipt_id: receipt.body.receipt_id,
    };
    const retryHeaders = {
      ...(baseForward.headers as Record<string, string>),
      'payment-signature': Buffer.from(JSON.stringify(paymentProof), 'utf8').toString('base64url'),
    };
    const paidResponse = await fetch(targetUrl, { ...baseForward, headers: retryHeaders });
    const receiptHeader = Buffer.from(
      JSON.stringify({
        receipt_id: receipt.body.receipt_id,
        receipt_hash: receipt.hash,
        settlement_ref: settlement.ref,
        policy_decision: policyDecision,
      }),
      'utf8',
    ).toString('base64url');
    await relayResponse(res, paidResponse, { 'payment-response': receiptHeader });
  }

  return createServer((req, res) => {
    handle(req, res).catch((error: unknown) => {
      if (!res.headersSent) {
        sendJson(res, 502, {
          decision: 'denied',
          reason: 'proxy_error',
          message: error instanceof Error ? error.message : String(error),
        });
      } else {
        res.end();
      }
    });
  });
}

async function relayResponse(
  res: ServerResponse,
  upstream: Response,
  extraHeaders: Record<string, string> = {},
): Promise<void> {
  const payload = Buffer.from(await upstream.arrayBuffer());
  const headers: Record<string, string | number> = {
    'content-type': upstream.headers.get('content-type') ?? 'application/octet-stream',
    'content-length': payload.length,
    ...extraHeaders,
  };
  res.writeHead(upstream.status, headers);
  res.end(payload);
}
