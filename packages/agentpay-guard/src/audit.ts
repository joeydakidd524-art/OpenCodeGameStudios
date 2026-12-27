/**
 * Audit export for AgentPay Guard receipt logs.
 *
 * `buildAuditBundle` verifies the hash chain and signatures first, then
 * summarizes decisions, spend by asset, rails, merchants, and denied reasons.
 * A tampered log produces `verified: false` with errors and must be treated as
 * unusable evidence.
 */
import { verifyReceiptLog, type ReceiptEntry } from './receipt.ts';
import type { KeyLike } from './token.ts';

export interface AuditSummary {
  receipts: number;
  decisions: Record<string, number>;
  approved_or_allowed: number;
  denied: number;
  denied_reasons: Record<string, number>;
  /** Sum of amounts in atomic/base units for allowed and approved receipts. */
  totals_by_asset: Record<string, number>;
  rails: Record<string, number>;
  merchants: Record<string, number>;
  first_issued_at: number | null;
  last_issued_at: number | null;
}

export interface AuditBundle {
  v: 1;
  generated_at: number;
  verified: boolean;
  errors: string[];
  summary: AuditSummary;
  entries: ReceiptEntry[];
}

function bump(map: Record<string, number>, key: string, amount = 1): void {
  map[key] = (map[key] ?? 0) + amount;
}

export function summarizeReceipts(entries: ReceiptEntry[]): AuditSummary {
  const decisions: Record<string, number> = {};
  const deniedReasons: Record<string, number> = {};
  const totalsByAsset: Record<string, number> = {};
  const rails: Record<string, number> = {};
  const merchants: Record<string, number> = {};
  let approvedOrAllowed = 0;
  let denied = 0;
  let first: number | null = null;
  let last: number | null = null;

  for (const entry of entries) {
    const body = entry.body;
    bump(decisions, body.policy_decision);
    bump(rails, body.rail);
    bump(merchants, body.merchant);
    if (body.policy_decision === 'denied') {
      denied += 1;
      if (body.denied_reason) bump(deniedReasons, body.denied_reason);
    } else {
      approvedOrAllowed += 1;
      bump(totalsByAsset, body.asset, body.amount);
    }
    if (first === null || body.issued_at < first) first = body.issued_at;
    if (last === null || body.issued_at > last) last = body.issued_at;
  }

  return {
    receipts: entries.length,
    decisions,
    approved_or_allowed: approvedOrAllowed,
    denied,
    denied_reasons: deniedReasons,
    totals_by_asset: totalsByAsset,
    rails,
    merchants,
    first_issued_at: first,
    last_issued_at: last,
  };
}

export function buildAuditBundle(
  entries: ReceiptEntry[],
  publicKey: KeyLike,
  now: () => number = () => Math.floor(Date.now() / 1000),
): AuditBundle {
  const verification = verifyReceiptLog(entries, publicKey);
  return {
    v: 1,
    generated_at: now(),
    verified: verification.ok,
    errors: verification.errors,
    summary: summarizeReceipts(entries),
    entries,
  };
}
