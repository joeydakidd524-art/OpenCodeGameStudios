import { createHmac, timingSafeEqual } from 'node:crypto';

export interface StripeIssuingConfig {
  secretKey: string; // sk_test_... or sk_live_...
  webhookSecret?: string;
  apiBase?: string; // default https://api.stripe.com
}

export interface StripeResult<T = any> { ok: boolean; status: number; data?: T; error?: string; }

async function stripeRequest<T>(cfg: StripeIssuingConfig, method: string, path: string, body?: Record<string, any>): Promise<StripeResult<T>> {
  const base = (cfg.apiBase || 'https://api.stripe.com').replace(/\/$/, '');
  const headers: Record<string, string> = {
    'Authorization': `Bearer ${cfg.secretKey}`,
    'Content-Type': 'application/x-www-form-urlencoded',
  };
  const res = await fetch(base + path, { method, headers, body: body ? encodeForm(body) : undefined });
  const text = await res.text();
  let data: any; try { data = JSON.parse(text); } catch { data = { raw: text }; }
  if (!res.ok) return { ok: false, status: res.status, error: data?.error?.message || data?.error?.type || `stripe_${res.status}`, data };
  return { ok: true, status: res.status, data };
}

function encodeForm(obj: Record<string, any>, prefix = ''): string {
  const parts: string[] = [];
  for (const [k, v] of Object.entries(obj)) {
    if (v === undefined || v === null) continue;
    const key = prefix ? `${prefix}[${k}]` : k;
    if (typeof v === 'object' && !Array.isArray(v)) parts.push(encodeForm(v, key));
    else if (Array.isArray(v)) v.forEach((item, i) => { if (typeof item === 'object') parts.push(encodeForm(item, `${key}[${i}]`)); else parts.push(`${encodeURIComponent(`${key}[${i}]`)}=${encodeURIComponent(String(item))}`); });
    else parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(String(v))}`);
  }
  return parts.filter(Boolean).join('&');
}

export function stripeModeFromKey(secretKey: string): 'sandbox' | 'live' | 'unknown' {
  if (secretKey.startsWith('sk_test_')) return 'sandbox';
  if (secretKey.startsWith('sk_live_')) return 'live';
  return 'unknown';
}

export class StripeIssuingClient {
  cfg: StripeIssuingConfig;
  constructor(cfg: StripeIssuingConfig) { this.cfg = cfg; }
  mode() { return stripeModeFromKey(this.cfg.secretKey); }

  async balance(): Promise<StripeResult> {
    return stripeRequest(this.cfg, 'GET', '/v1/balance');
  }

  async createCardholder(params: { name: string; email: string; type?: 'individual'|'company'; billing?: any }): Promise<StripeResult> {
    return stripeRequest(this.cfg, 'POST', '/v1/issuing/cardholders', {
      name: params.name, email: params.email, type: params.type || 'individual',
      billing: params.billing || { address: { line1: '123 Main St', city: 'San Francisco', state: 'CA', postal_code: '94111', country: 'US' } },
      status: 'active',
    });
  }

  async createCard(params: { cardholder: string; currency?: string; type?: 'virtual'|'physical'; spending_controls?: any }): Promise<StripeResult> {
    return stripeRequest(this.cfg, 'POST', '/v1/issuing/cards', {
      cardholder: params.cardholder, currency: params.currency || 'usd', type: params.type || 'virtual',
      ...(params.spending_controls ? { spending_controls: params.spending_controls } : {}),
    });
  }

  // Sandbox/test helper: simulate an authorization (Stripe test mode only)
  async createTestAuthorization(params: { card: string; amount: number; currency?: string; merchant_data?: any }): Promise<StripeResult> {
    return stripeRequest(this.cfg, 'POST', '/v1/test_helpers/issuing/authorizations', {
      card: params.card, amount: Math.round(params.amount), currency: params.currency || 'usd',
      ...(params.merchant_data ? { merchant_data: params.merchant_data } : {}),
    });
  }

  async approveAuthorization(authorizationId: string): Promise<StripeResult> {
    return stripeRequest(this.cfg, 'POST', `/v1/issuing/authorizations/${encodeURIComponent(authorizationId)}/approve`);
  }
  async declineAuthorization(authorizationId: string): Promise<StripeResult> {
    return stripeRequest(this.cfg, 'POST', `/v1/issuing/authorizations/${encodeURIComponent(authorizationId)}/decline`);
  }

  verifyWebhookSignature(payload: string, sigHeader: string | undefined): { ok: boolean; error?: string } {
    if (!this.cfg.webhookSecret) return { ok: false, error: 'missing_webhook_secret' };
    if (!sigHeader) return { ok: false, error: 'missing_signature' };
    const parts = Object.fromEntries(sigHeader.split(',').map(p => { const i=p.indexOf('='); return [p.slice(0,i), p.slice(i+1)]; }));
    const t = parts['t']; const v1 = parts['v1'];
    if (!t || !v1) return { ok: false, error: 'malformed_signature' };
    const expected = createHmac('sha256', this.cfg.webhookSecret).update(`${t}.${payload}`, 'utf8').digest('hex');
    try {
      const a = Buffer.from(expected, 'hex'); const b = Buffer.from(v1, 'hex');
      if (a.length !== b.length || !timingSafeEqual(a,b)) return { ok: false, error: 'signature_mismatch' };
    } catch { return { ok: false, error: 'signature_mismatch' }; }
    const age = Math.floor(Date.now()/1000) - Number(t);
    if (Math.abs(age) > 300) return { ok: false, error: 'timestamp_out_of_range' };
    return { ok: true };
  }
}
