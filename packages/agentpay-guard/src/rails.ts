/**
 * Michael rail profiles — a unified control plane that integrates a piece of:
 * - Mastercard Agent Pay: mandate + consumer controls / human confirmation
 * - Prava: human-in-the-loop approval queue
 * - Coinbase Agentic Wallets & x402: crypto + API micropayments (EIP-3009/USDC)
 * - Tempo: metered micropayment rail profile (adapter configurable)
 */

export type MichaelRailId =
  | 'mastercard_agent_pay'
  | 'prava_hitl'
  | 'coinbase_x402'
  | 'tempo_micropayment'
  | 'stripe_issuing'
  | 'agentcard';

export interface RailProfile {
  id: MichaelRailId;
  label: string;
  kind: 'mandate' | 'hitl' | 'crypto_micropayment' | 'micropayment';
  description: string;
  requiresHumanApproval: boolean;
  settlement: 'policy_only' | 'x402' | 'adapter';
}

export const RAIL_PROFILES: Record<MichaelRailId, RailProfile> = {
  mastercard_agent_pay: {
    id: 'mastercard_agent_pay',
    label: 'Mastercard Agent Pay',
    kind: 'mandate',
    description:
      'Mandate-based agent payments with explicit spend controls and human confirmation for sensitive actions.',
    requiresHumanApproval: true,
    settlement: 'policy_only',
  },
  prava_hitl: {
    id: 'prava_hitl',
    label: 'Prava',
    kind: 'hitl',
    description: 'Human-in-the-loop approval gate before any settlement.',
    requiresHumanApproval: true,
    settlement: 'policy_only',
  },
  coinbase_x402: {
    id: 'coinbase_x402',
    label: 'Coinbase Agentic Wallets & x402',
    kind: 'crypto_micropayment',
    description:
      'Crypto/API micropayments via x402 exact scheme (EIP-3009 USDC) with verifiable settlement.',
    requiresHumanApproval: false,
    settlement: 'x402',
  },
  tempo_micropayment: {
    id: 'tempo_micropayment',
    label: 'Tempo',
    kind: 'micropayment',
    description:
      'Metered micropayment rail profile for low-latency API payments; settlement adapter configurable.',
    requiresHumanApproval: false,
    settlement: 'adapter',
  },
  stripe_issuing: {
    id: 'stripe_issuing',
    label: 'Stripe Issuing',
    kind: 'mandate',
    description:
      'Card-issuing spend controls: per-agent virtual cards/budgets, merchant/category limits, and real-time authorization decisions.',
    requiresHumanApproval: true,
    settlement: 'adapter',
  },
  agentcard: {
    id: 'agentcard',
    label: 'Agentcard',
    kind: 'mandate',
    description:
      'Agent identity + payment card profile for controlled agent spend, with policy limits and auditable approvals.',
    requiresHumanApproval: true,
    settlement: 'adapter',
  },
};

export function getRailProfile(id: string): RailProfile | undefined {
  return (RAIL_PROFILES as Record<string, RailProfile | undefined>)[id];
}

export function listRailProfiles(): RailProfile[] {
  return Object.values(RAIL_PROFILES);
}
