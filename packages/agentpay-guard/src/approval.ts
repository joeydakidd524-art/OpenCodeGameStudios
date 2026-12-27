import { createInterface } from 'node:readline/promises';
import { stdin, stdout } from 'node:process';
import type { PaymentTerms } from './policy.ts';
import type { SpendTokenClaims } from './token.ts';

export interface ApprovalRequest {
  agent: string;
  claims: SpendTokenClaims;
  terms: PaymentTerms;
}

export interface ApprovalHandler {
  /** Resolve true to allow the payment, false to deny it. */
  request(req: ApprovalRequest): Promise<boolean>;
}

/** Interactive terminal prompt. Empty answer or timeout denies. */
export class ConsoleApproval implements ApprovalHandler {
  timeoutMs: number;

  constructor(timeoutMs = 60_000) {
    this.timeoutMs = timeoutMs;
  }

  async request(req: ApprovalRequest): Promise<boolean> {
    const rl = createInterface({ input: stdin, output: stdout });
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      const question =
        `Approve payment of ${req.terms.amount} ${req.terms.asset} to ` +
        `${req.terms.merchant} for ${req.terms.resource} (agent ${req.agent})? [y/N] `;
      const timeoutPromise = new Promise<string>((resolve) => {
        timer = setTimeout(() => resolve(''), this.timeoutMs);
        timer.unref();
      });
      const answer = await Promise.race([rl.question(question), timeoutPromise]);
      // The timeout must not fire after the question was answered.
      if (timer !== undefined) {
        clearTimeout(timer);
      }
      const normalized = answer.trim().toLowerCase();
      return normalized === 'y' || normalized === 'yes';
    } finally {
      rl.close();
    }
  }
}

/** Test/demo handler that approves everything. */
export class AutoApprove implements ApprovalHandler {
  async request(): Promise<boolean> {
    return true;
  }
}

/** Test/demo handler that denies everything. */
export class AutoDeny implements ApprovalHandler {
  async request(): Promise<boolean> {
    return false;
  }
}
