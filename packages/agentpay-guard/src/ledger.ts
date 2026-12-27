import type { PaymentTerms } from './policy.ts';

export interface Settlement {
  /** Rail-specific settlement reference (mock id, tx hash, ledger entry id). */
  ref: string;
  rail: string;
  amount: number;
  asset: string;
}

export interface LedgerAdapter {
  readonly rail: string;
  pay(terms: PaymentTerms): Promise<Settlement>;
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
