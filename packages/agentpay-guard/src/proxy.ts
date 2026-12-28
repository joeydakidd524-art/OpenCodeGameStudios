import {
  createServer,
  type IncomingMessage,
  type Server,
  type ServerResponse,
} from 'node:http';
import { randomUUID } from 'node:crypto';
import { TokenError, verifyToken, type KeyLike, type SpendTokenClaims } from './token.ts';
import { evaluatePolicy, type PaymentTerms } from './policy.ts';
import type { SpendStore } from './state.ts';
import {
  isDeferredLedger,
  isDirectLedger,
  type DeferredLedgerAdapter,
  type LedgerAdapter,
  type Settlement,
} from './ledger.ts';
import type { ReceiptEntry, ReceiptLog } from './receipt.ts';
import type { ApprovalHandler } from './approval.ts';
import {
  isX402PaymentRequired,
  parseX402PaymentRequired,
  type X402PaymentRequiredV2,
} from './x402.ts';

export interface ProxyOptions {
  /** Base URL of the upstream paid service, e.g. http://127.0.0.1:4000 */
  upstreamBaseUrl: string;
  /** Issuer public key used to verify Spend Tokens. */
  publicKey: KeyLike;
  /** Required `aud` value for tokens accepted by this proxy. */
  scope: string;
  /** Synchronous mock/metered ledger, or deferred x402 signer. */
  ledger: LedgerAdapter | DeferredLedgerAdapter;
  spendStore: SpendStore;
  receiptLog: ReceiptLog;
  approvalHandler: ApprovalHandler;
  /** Injectable clock returning unix seconds (tests). */
  now?: () => number;
  /** Choose which x402 accepts[] entry to pay; defaults to the first valid one. */
  x402SelectRequirement?: (required: X402PaymentRequiredV2) => number | undefined;
  /**
   * Cap on request/response body bytes; defaults to 8 MiB. Larger bodies
   * are rejected (413) instead of being buffered without bound.
   */
  maxBodyBytes?: number;
}

export interface ParsePaymentRequiredOptions {
  selectRequirement?: (required: X402PaymentRequiredV2) => number | undefined;
}

const STRIPPED_REQUEST_HEADERS = new Set([
  'x-spend-token',
  'payment-signature',
  'payment-response',
  'x-agentpay-receipt',
  'host',
  'connection',
  'content-length',
]);

/**
 * Decode a `PAYMENT-REQUIRED` header into payment terms.
 *
 * Supports both the AgentPay Phase 1 shape (base64url JSON with merchant,
 * resource, amount, asset) and x402 v2 `PaymentRequired` (base64 JSON with
 * x402Version: 2 and accepts[]). x402 terms carry their raw context under
 * `terms.x402` and normalize the merchant to the requirement's `payTo`.
 */
export function parsePaymentRequired(
  header: string | null | undefined,
  options: ParsePaymentRequiredOptions = {},
): PaymentTerms | null {
  if (!header) return null;
  let decoded: unknown;
  try {
    // Accept canonical base64, padded or not, as well as base64url.
    const normalized = header.trim().replace(/-/g, '+').replace(/_/g, '/');
    decoded = JSON.parse(Buffer.from(normalized, 'base64').toString('utf8')) as unknown;
  } catch {
    return null;
  }
  if (isX402PaymentRequired(decoded)) {
    return parseX402PaymentRequired(
      decoded,
      options.selectRequirement ? { selectRequirement: options.selectRequirement } : {},
    );
  }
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
}

const DEFAULT_MAX_BODY_BYTES = 8 * 1024 * 1024;

/** Thrown when a request or response body exceeds the configured cap. */
export class BodyTooLargeError extends Error {
  constructor() {
    super('body exceeds maximum allowed size');
    this.name = 'BodyTooLargeError';
  }
}

async function readBody(req: IncomingMessage, maxBytes: number): Promise<Buffer> {
  const chunks: Buffer[] = [];
  let total = 0;
  for await (const chunk of req) {
    const buf = typeof chunk === 'string' ? Buffer.from(chunk) : chunk;
    total += buf.length;
    if (total > maxBytes) {
      throw new BodyTooLargeError();
    }
    chunks.push(buf);
  }
  return Buffer.concat(chunks);
}

/**
 * Build the upstream URL for a proxied request. Absolute-form request
 * targets (proxy-style absolute URLs) are used as-is; otherwise the
 * request path is appended to the upstream base.
 */
function buildTargetUrl(upstreamBase: string, requestUrl: string | undefined): string {
  const url = requestUrl ?? '/';
  if (/^https?:\/\//i.test(url) || url.startsWith('//')) {
    return url;
  }
  return `${upstreamBase}${url}`;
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
    'access-control-allow-origin': '*',
    'access-control-allow-headers': 'content-type, x-spend-token, payment-signature, x-michael-rail, x-michael-rail-meta',
    'access-control-allow-methods': 'GET,POST,PUT,DELETE,OPTIONS',
  });
  res.end(body);
}

function errorReason(error: unknown, fallback: string): string {
  if (error && typeof error === 'object' && 'code' in error && typeof error.code === 'string') {
    return error.code;
  }
  return fallback;
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function receiptSummaryHeader(
  receipt: ReceiptEntry,
  settlement: Settlement,
  policyDecision: string,
): string {
  return Buffer.from(
    JSON.stringify({
      receipt_id: receipt.body.receipt_id,
      receipt_hash: receipt.hash,
      settlement_ref: settlement.ref,
      policy_decision: policyDecision,
      ...(settlement.pending ? { pending: true } : {}),
    }),
    'utf8',
  ).toString('base64url');
}

/**
 * Create the payment proxy server. The agent sends requests through this
 * proxy with an `x-spend-token` header. When the upstream replies 402 with
 * `PAYMENT-REQUIRED` terms, the proxy enforces policy, settles via the
 * LedgerAdapter, records a signed receipt, and retries with
 * `PAYMENT-SIGNATURE`.
 *
 * With a deferred ledger (x402), the proxy signs the payment on retry,
 * settles only after the resource server returns a successful
 * `PAYMENT-RESPONSE`, and relays that protocol header alongside an
 * `X-AGENTPAY-RECEIPT` summary.
 */
export function createPaymentProxy(options: ProxyOptions): Server {
  const now = options.now ?? (() => Math.floor(Date.now() / 1000));
  const upstreamBase = options.upstreamBaseUrl.replace(/\/+$/, '');
  const maxBodyBytes = options.maxBodyBytes ?? DEFAULT_MAX_BODY_BYTES;

  async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
    if (req.method === 'OPTIONS') {
      res.writeHead(204, {
        'access-control-allow-origin': '*',
        'access-control-allow-headers': 'content-type, x-spend-token, payment-signature, x-michael-rail, x-michael-rail-meta',
        'access-control-allow-methods': 'GET,POST,PUT,DELETE,OPTIONS',
      });
      res.end();
      return;
    }
    // Control-plane endpoints for mobile/browser approval (HttpApproval).
    const urlPath = (req.url ?? '/').split('?')[0];
    if (urlPath.startsWith('/__agentpay/approvals')) {
      const handler: any = options.approvalHandler as any;
      res.setHeader('access-control-allow-origin', '*');
      res.setHeader('access-control-allow-methods', 'GET,POST,OPTIONS');
      res.setHeader('access-control-allow-headers', 'content-type');
      if (req.method === 'OPTIONS') { res.statusCode = 204; res.end(); return; }
      if (typeof handler.list !== 'function' || typeof handler.resolve !== 'function') {
        sendJson(res, 404, { error: 'approval_handler_not_http' });
        return;
      }
      if (req.method === 'GET' && urlPath === '/__agentpay/approvals') {
        sendJson(res, 200, { pending: handler.list() });
        return;
      }
      if (req.method === 'POST') {
        const id = decodeURIComponent(urlPath.slice('/__agentpay/approvals/'.length));
        let body: any = {};
        try { body = JSON.parse((await readBody(req, 64 * 1024)).toString('utf8') || '{}'); } catch { body = {}; }
        const approved = body.approved === true;
        const ok = handler.resolve(id, approved);
        sendJson(res, ok ? 200 : 404, { ok, id, approved });
        return;
      }
      sendJson(res, 405, { error: 'method_not_allowed' });
      return;
    }

    const tokenHeader = req.headers['x-spend-token'];
    const token = Array.isArray(tokenHeader) ? tokenHeader[0] : tokenHeader;
    const selectedRailHeader = req.headers['x-michael-rail'];
    const selectedRail = Array.isArray(selectedRailHeader) ? selectedRailHeader[0] : selectedRailHeader;
    if (selectedRail) res.setHeader('x-michael-rail', String(selectedRail));
    if (!token) {
      sendJson(res, 401, { decision: 'denied', reason: 'missing_token' });
      return;
    }

    const targetUrl = buildTargetUrl(upstreamBase, req.url);
    let body: Buffer;
    try {
      body = await readBody(req, maxBodyBytes);
    } catch (error) {
      if (error instanceof BodyTooLargeError) {
        sendJson(res, 413, { decision: 'denied', reason: 'body_too_large' });
        return;
      }
      throw error;
    }
    const baseForward: RequestInit = {
      method: req.method ?? 'GET',
      headers: forwardHeaders(req),
      ...(body.length > 0 ? { body } : {}),
    };

    const firstResponse = await fetch(targetUrl, baseForward);
    if (firstResponse.status !== 402) {
      // Gate the relay on token verification: an unverifiable token must
      // not observe upstream response content.
      try {
        verifyToken(token, options.publicKey);
      } catch (error) {
        const reason = error instanceof TokenError ? error.code : 'invalid_token';
        sendJson(res, 403, { decision: 'denied', reason });
        return;
      }
      await relayResponse(res, firstResponse, {}, maxBodyBytes);
      return;
    }
    const requiredHeader = firstResponse.headers.get('payment-required');
    await firstResponse.arrayBuffer().catch(() => undefined);

    const terms = parsePaymentRequired(
      requiredHeader,
      options.x402SelectRequirement ? { selectRequirement: options.x402SelectRequirement } : {},
    );
    if (!terms) {
      sendJson(res, 502, { decision: 'denied', reason: 'invalid_payment_terms' });
      return;
    }

    const logDenied = (entry: {
      agent: string;
      nonce: string;
      reason: string;
      message?: string;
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
    const railRequiresHitl = selectedRail === 'prava_hitl' || selectedRail === 'mastercard_agent_pay' || selectedRail === 'stripe_issuing' || selectedRail === 'agentcard';
    if (decision.decision === 'approval_required' || (railRequiresHitl && decision.decision === 'allowed')) {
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
      // The approval wait may have outlived the token: re-verify the token
      // and re-run policy before committing the reservation.
      options.spendStore.release(claims.nonce, paymentId);
      let rechecked: SpendTokenClaims;
      try {
        rechecked = verifyToken(token, options.publicKey);
      } catch (error) {
        const reason = error instanceof TokenError ? error.code : 'invalid_token';
        logDenied({ agent: claims.sub, nonce: claims.nonce, reason });
        sendJson(res, 403, { decision: 'denied', reason });
        return;
      }
      const recheck = evaluatePolicy(
        rechecked,
        terms,
        options.spendStore.view(rechecked.nonce),
        now(),
        options.scope,
      );
      if (recheck.decision === 'denied') {
        logDenied({ agent: rechecked.sub, nonce: rechecked.nonce, reason: recheck.reason });
        sendJson(res, 403, { decision: 'denied', reason: recheck.reason });
        return;
      }
      // Policy still allows: re-apply the spend reservation.
      const reservationAgain = options.spendStore.tryReserve(rechecked.nonce, paymentId, terms.amount);
      if (!reservationAgain.ok) {
        logDenied({ agent: rechecked.sub, nonce: rechecked.nonce, reason: reservationAgain.reason });
        sendJson(res, 409, { decision: 'denied', reason: reservationAgain.reason });
        return;
      }
      policyDecision = 'approved_by_human';
      claims = rechecked;
    }

    if (isDeferredLedger(options.ledger)) {
      await handleDeferred({
        ledger: options.ledger,
        terms,
        claims,
        targetUrl,
        baseForward,
        paymentId,
        policyDecision,
        res,
        logDenied,
      });
      return;
    }

    if (!isDirectLedger(options.ledger)) {
      options.spendStore.release(claims.nonce, paymentId);
      logDenied({ agent: claims.sub, nonce: claims.nonce, reason: 'ledger_not_configured' });
      sendJson(res, 502, { decision: 'denied', reason: 'ledger_not_configured' });
      return;
    }

    let settlement: Settlement;
    try {
      settlement = await options.ledger.pay(terms);
    } catch (error) {
      options.spendStore.release(claims.nonce, paymentId);
      const reason = errorReason(error, 'settlement_failed');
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
    const receiptHeader = receiptSummaryHeader(receipt, settlement, policyDecision);
    await relayResponse(res, paidResponse, { 'payment-response': receiptHeader }, maxBodyBytes);
  }

  async function handleDeferred(context: {
    ledger: DeferredLedgerAdapter;
    terms: PaymentTerms;
    claims: { sub: string; nonce: string };
    targetUrl: string;
    baseForward: RequestInit;
    paymentId: string;
    policyDecision: 'allowed' | 'approved_by_human';
    res: ServerResponse;
    logDenied: (entry: { agent: string; nonce: string; reason: string }) => ReceiptEntry;
  }): Promise<void> {
    const { ledger, terms, claims, targetUrl, baseForward, paymentId, policyDecision, res, logDenied } =
      context;

    let prepared;
    try {
      prepared = await ledger.prepare(terms);
    } catch (error) {
      options.spendStore.release(claims.nonce, paymentId);
      const reason = errorReason(error, 'prepare_failed');
      logDenied({ agent: claims.sub, nonce: claims.nonce, reason });
      sendJson(res, 502, { decision: 'denied', reason, message: errorMessage(error) });
      return;
    }

    let paidResponse: Response;
    try {
      const retryHeaders = {
        ...(baseForward.headers as Record<string, string>),
        ...prepared.headers,
      };
      paidResponse = await fetch(targetUrl, { ...baseForward, headers: retryHeaders });
    } catch (error) {
      prepared.cancel();
      options.spendStore.release(claims.nonce, paymentId);
      logDenied({ agent: claims.sub, nonce: claims.nonce, reason: 'upstream_error' });
      sendJson(res, 502, {
        decision: 'denied',
        reason: 'upstream_error',
        message: errorMessage(error),
      });
      return;
    }

    let settlement: Settlement;
    try {
      settlement = await prepared.settle(paidResponse);
    } catch (error) {
      prepared.cancel();
      options.spendStore.release(claims.nonce, paymentId);
      await paidResponse.arrayBuffer().catch(() => undefined);
      const reason = errorReason(error, 'settlement_failed');
      logDenied({ agent: claims.sub, nonce: claims.nonce, reason });
      sendJson(res, 502, { decision: 'denied', reason, message: errorMessage(error) });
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

    const protocolSettlement = paidResponse.headers.get('payment-response');
    const extraHeaders: Record<string, string> = {
      'x-agentpay-receipt': receiptSummaryHeader(receipt, settlement, policyDecision),
    };
    if (protocolSettlement) extraHeaders['payment-response'] = protocolSettlement;
    await relayResponse(res, paidResponse, extraHeaders, maxBodyBytes);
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

const STRIPPED_RESPONSE_HEADERS = new Set([
  'content-length',
  'transfer-encoding',
  'connection',
  'keep-alive',
  'upgrade',
  'payment-required',
  'payment-response',
  'x-agentpay-receipt',
]);

async function readBoundedResponseBody(upstream: Response, maxBytes: number): Promise<Buffer> {
  const contentLength = upstream.headers.get('content-length');
  if (contentLength !== null) {
    const parsed = Number(contentLength);
    if (Number.isFinite(parsed) && parsed > maxBytes) throw new BodyTooLargeError();
  }
  if (!upstream.body) {
    return Buffer.from(await upstream.arrayBuffer());
  }
  const reader = upstream.body.getReader();
  const chunks: Buffer[] = [];
  let total = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > maxBytes) throw new BodyTooLargeError();
      chunks.push(Buffer.from(value.buffer, value.byteOffset, value.byteLength));
    }
  } finally {
    try {
      reader.releaseLock();
    } catch {
      // The stream may already be cancelled.
    }
  }
  return Buffer.concat(chunks);
}

async function relayResponse(
  res: ServerResponse,
  upstream: Response,
  extraHeaders: Record<string, string> = {},
  maxBytes: number = DEFAULT_MAX_BODY_BYTES,
): Promise<void> {
  let payload: Buffer;
  try {
    payload = await readBoundedResponseBody(upstream, maxBytes);
  } catch (error) {
    if (error instanceof BodyTooLargeError) {
      // Cancel the upstream body so oversized responses are not held open.
      try {
        if (upstream.body) await upstream.body.cancel();
      } catch {
        // Best effort only.
      }
      if (!res.headersSent) {
        sendJson(res, 413, { decision: 'denied', reason: 'body_too_large' });
      } else {
        res.destroy();
      }
      return;
    }
    throw error;
  }
  const headers: Record<string, string | number> = {};
  upstream.headers.forEach((value, name) => {
    if (!STRIPPED_RESPONSE_HEADERS.has(name.toLowerCase())) headers[name.toLowerCase()] = value;
  });
  headers['content-type'] ??= upstream.headers.get('content-type') ?? 'application/octet-stream';
  headers['content-length'] = payload.length;
  Object.assign(headers, extraHeaders);
  res.writeHead(upstream.status, headers);
  res.end(payload);
}
