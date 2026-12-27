import { isAddress } from './secp256k1.ts';
import type { SpendTokenClaims } from './token.ts';
import type { X402PaymentContext } from './x402.ts';

/** Payment terms advertised by a paid endpoint in its 402 response. */
export interface PaymentTerms {
  merchant: string;
  resource: string;
  /** Integer amount in atomic units of `asset` (for USDC, 1e-6 units). */
  amount: number;
  asset: string;
  network?: string;
  payTo?: string;
  scheme?: string;
  /** Raw x402 v2 challenge context when the terms came from an x402 server. */
  x402?: X402PaymentContext;
}

export interface SpendStateView {
  spent: number;
  pending: number;
}

export type DenyReason =
  | 'token_expired'
  | 'wrong_scope'
  | 'invalid_amount'
  | 'merchant_denied'
  | 'merchant_not_allowed'
  | 'per_tx_exceeded'
  | 'budget_exceeded';

/**
 * Merchant comparison that is exact, or case-insensitive when both values
 * are EVM addresses (addresses are case-insensitive hex).
 */
function sameMerchant(a: string, b: string): boolean {
  if (a === b) return true;
  return isAddress(a) && isAddress(b) && a.toLowerCase() === b.toLowerCase();
}

export type PolicyDecision =
  | { decision: 'allowed'; claims: SpendTokenClaims }
  | { decision: 'approval_required'; claims: SpendTokenClaims }
  | { decision: 'denied'; reason: DenyReason; claims: SpendTokenClaims };

/**
 * Pure policy evaluation. Does not mutate state; the caller is responsible
 * for reserving/committing spend after this returns allowed.
 */
export function evaluatePolicy(
  claims: SpendTokenClaims,
  terms: PaymentTerms,
  state: SpendStateView,
  nowSeconds: number,
  scope?: string,
): PolicyDecision {
  if (nowSeconds >= claims.expires) {
    return { decision: 'denied', reason: 'token_expired', claims };
  }
  if (scope !== undefined && claims.aud !== scope) {
    return { decision: 'denied', reason: 'wrong_scope', claims };
  }
  if (!Number.isSafeInteger(terms.amount) || terms.amount <= 0) {
    return { decision: 'denied', reason: 'invalid_amount', claims };
  }
  if (claims.deny && claims.deny.some((merchant) => sameMerchant(merchant, terms.merchant))) {
    return { decision: 'denied', reason: 'merchant_denied', claims };
  }
  if (!claims.allow.some((merchant) => sameMerchant(merchant, terms.merchant))) {
    return { decision: 'denied', reason: 'merchant_not_allowed', claims };
  }
  if (terms.amount > claims.per_tx_max) {
    return { decision: 'denied', reason: 'per_tx_exceeded', claims };
  }
  if (state.spent + state.pending + terms.amount > claims.budget_max) {
    return { decision: 'denied', reason: 'budget_exceeded', claims };
  }
  if (terms.amount > claims.approve_over) {
    return { decision: 'approval_required', claims };
  }
  return { decision: 'allowed', claims };
}
