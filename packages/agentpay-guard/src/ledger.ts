import type { PaymentTerms } from './policy.ts';

export interface Settlement {
  /** Rail-specific settlement reference (mock id, tx hash, ledger entry id). */
  ref: string;
  rail: string;
  amount: number;
  asset: string;
  /**
   * True when the rail accepted/broadcast the payment but finality is not yet
   * confirmed (for example, x402 `settlement_pending`). The proxy records the
   * spend conservatively so the budget cannot be overrun while reconciling.
   */
  pending?: boolean;
}

/** A ledger that settles synchronously as part of the proxy request. */
export interface LedgerAdapter {
  readonly rail: string;
  pay(terms: PaymentTerms): Promise<Settlement>;
}

/**
 * A payment prepared by a deferred ledger (such as x402). The proxy sends
 * `headers` on the retried upstream request, then calls `settle(response)` to
 * read the rail's proof that money actually moved.
 */
export interface PreparedPayment {
  headers: Record<string, string>;
  settle(response: Response): Promise<Settlement>;
  /** Release any local state if the payment will not complete. */
  cancel(): void;
}

/**
 * A ledger that authorizes a payment before the request and only commits it
 * after the resource server confirms settlement (x402 exact flow).
 */
export interface DeferredLedgerAdapter {
  readonly rail: string;
  prepare(terms: PaymentTerms): Promise<PreparedPayment>;
}

export function isDeferredLedger(ledger: unknown): ledger is DeferredLedgerAdapter {
  return (
    !!ledger &&
    typeof ledger === 'object' &&
    typeof (ledger as { prepare?: unknown }).prepare === 'function'
  );
}

export function isDirectLedger(ledger: unknown): ledger is LedgerAdapter {
  return (
    !!ledger &&
    typeof ledger === 'object' &&
    typeof (ledger as { pay?: unknown }).pay === 'function'
  );
}

export class LedgerError extends Error {
  code: string;

  constructor(code: string, message: string) {
    super(message);
    this.name = 'LedgerError';
    this.code = code;
  }
}

/**
 * Development ledger with no real money or chain. Debits a single funder
 * account and credits the merchant so tests can assert balances.
 */
export class MockLedger implements LedgerAdapter {
  readonly rail = 'mock';
  funder: string;
  balances: Map<string, number> = new Map();
  counter = 0;

  constructor(funder: string, openingBalance: number) {
    this.funder = funder;
    this.balances.set(funder, openingBalance);
  }

  balance(account: string): number {
    return this.balances.get(account) ?? 0;
  }

  async pay(terms: PaymentTerms): Promise<Settlement> {
    if (!Number.isSafeInteger(terms.amount) || terms.amount <= 0) {
      throw new LedgerError('invalid_amount', 'Payment amount must be a positive integer');
    }
    const available = this.balance(this.funder);
    if (available < terms.amount) {
      throw new LedgerError('insufficient_funds', 'Funder balance is insufficient');
    }
    this.balances.set(this.funder, available - terms.amount);
    this.balances.set(terms.merchant, this.balance(terms.merchant) + terms.amount);
    this.counter += 1;
    return {
      ref: `mock:${this.counter}`,
      rail: this.rail,
      amount: terms.amount,
      asset: terms.asset,
    };
  }
}
