import type { SpendStateView } from './policy.ts';

interface Bucket {
  spent: number;
  pending: Map<string, number>;
}

/**
 * In-memory spend state keyed by token nonce. Tracks committed spend and
 * in-flight reservations so concurrent requests cannot overrun a budget.
 * Swap for a persistent store later; the interface is intentionally small.
 */
export class SpendStore {
  buckets: Map<string, Bucket> = new Map();

  private bucket(nonce: string): Bucket {
    let bucket = this.buckets.get(nonce);
    if (!bucket) {
      bucket = { spent: 0, pending: new Map() };
      this.buckets.set(nonce, bucket);
    }
    return bucket;
  }

  view(nonce: string): SpendStateView {
    const bucket = this.bucket(nonce);
    let pending = 0;
    for (const amount of bucket.pending.values()) pending += amount;
    return { spent: bucket.spent, pending };
  }

  /** Reserve budget for a payment. Fails if the same payment id is already in flight. */
  tryReserve(
    nonce: string,
    paymentId: string,
    amount: number,
  ): { ok: true } | { ok: false; reason: 'duplicate_payment' } {
    const bucket = this.bucket(nonce);
    if (bucket.pending.has(paymentId)) {
      return { ok: false, reason: 'duplicate_payment' };
    }
    bucket.pending.set(paymentId, amount);
    return { ok: true };
  }

  /** Move a reservation into committed spend. */
  commit(nonce: string, paymentId: string): void {
    const bucket = this.bucket(nonce);
    const amount = bucket.pending.get(paymentId);
    if (amount === undefined) return;
    bucket.pending.delete(paymentId);
    bucket.spent += amount;
  }

  /** Drop a reservation without spending (denied, rejected, or failed). */
  release(nonce: string, paymentId: string): void {
    const bucket = this.bucket(nonce);
    bucket.pending.delete(paymentId);
  }
}
