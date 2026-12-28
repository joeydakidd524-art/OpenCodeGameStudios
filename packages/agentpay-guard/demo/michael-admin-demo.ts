import { createServer } from 'node:http';
import { readFileSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  MockLedger,
  ReceiptLog,
  SpendStore,
  createPaymentProxy,
  generateKeyPair,
  signToken,
  HttpApproval,
  AuthStore,
  StripeIssuingClient,
} from '../src/index.ts';

const __dirname = dirname(fileURLToPath(import.meta.url));
const adminHtml = readFileSync(resolve(__dirname, '../../apps/michael-admin/index.html'), 'utf8');
const appHtml = readFileSync(resolve(__dirname, '../../apps/agentpay-guard-android/app/src/main/assets/index.html'), 'utf8');
const landingHtml = (()=>{ try { return readFileSync(resolve(__dirname, '../../apps/michael-landing/index.html'),'utf8'); } catch { return '<h1>Michael</h1>'; } })();
const landingDemoHtml = (()=>{ try { return readFileSync(resolve(__dirname, '../../apps/michael-landing/demo.html'),'utf8'); } catch { return '<h1>Michael demo</h1>'; } })();

const { publicKey, privateKey } = await generateKeyPair();
const ledger = new MockLedger('agent-wallet', 10_000);
const store = new SpendStore();
const receipts = new ReceiptLog();
const approval = new HttpApproval(5 * 60_000);
const auth = new AuthStore(process.env.MICHAEL_AUTH_FILE || undefined, process.env.MICHAEL_SESSION_SECRET || 'michael-dev-secret-change-me');

const stripeKey = process.env.STRIPE_SECRET_KEY || '';
const stripeWebhookSecret = process.env.STRIPE_WEBHOOK_SECRET || '';
const stripe = stripeKey ? new StripeIssuingClient({ secretKey: stripeKey, webhookSecret: stripeWebhookSecret }) : null;

function json(res: any, status: number, body: any) {
  const data = JSON.stringify(body);
  res.writeHead(status, { 'content-type': 'application/json', 'access-control-allow-origin': '*', 'access-control-allow-headers': 'content-type, authorization', 'access-control-allow-methods': 'GET,POST,OPTIONS' });
  res.end(data);
}
async function readJson(req: any) { const chunks: Buffer[] = []; for await (const c of req) chunks.push(Buffer.from(c)); try { return JSON.parse(Buffer.concat(chunks).toString('utf8')||'{}'); } catch { return {}; } }
function authSession(req: any) { const h = req.headers['authorization']; const token = Array.isArray(h)?h[0]:h; return auth.verifySession(typeof token==='string' ? token.replace(/^Bearer\s+/i,'') : null); }

const upstream = createServer((req, res) => {
  res.writeHead(200, { 'content-type': 'application/json' });
  res.end(JSON.stringify({ ok: true, path: req.url, message: 'paid resource delivered' }));
});
await new Promise<void>(r => upstream.listen(Number(process.env.MICHAEL_UPSTREAM_PORT||8789), '127.0.0.1', r));

const proxy = createPaymentProxy({
  upstream: `http://127.0.0.1:${process.env.MICHAEL_UPSTREAM_PORT||8789}`,
  publicKey,
  ledger,
  spendStore: store,
  receiptLog: receipts,
  approvalHandler: approval,
  scope: 'merchant:api',
} as any);
await new Promise<void>(r => proxy.listen(Number(process.env.MICHAEL_PROXY_PORT||8787), '127.0.0.1', r));

const assetsDir = resolve(__dirname, '../../apps/agentpay-guard-android/app/src/main/assets');
const ui = createServer(async (req, res) => {
  const url = new URL(req.url || '/', 'http://127.0.0.1');
  if (req.method === 'OPTIONS') { res.writeHead(204, { 'access-control-allow-origin': '*', 'access-control-allow-headers': 'content-type, authorization', 'access-control-allow-methods': 'GET,POST,OPTIONS' }); res.end(); return; }

  // Auth (real sign-in/accounts)
  if (url.pathname === '/__michael/auth/register' && req.method === 'POST') {
    const body = await readJson(req); const out = auth.register(String(body.email||''), String(body.password||''));
    return json(res, out.ok ? 200 : 400, out);
  }
  if (url.pathname === '/__michael/auth/login' && req.method === 'POST') {
    const body = await readJson(req); const out = auth.login(String(body.email||''), String(body.password||''));
    return json(res, out.ok ? 200 : 401, out.ok ? { ok:true, session: out.session, account:{id:out.session.accountId,email:out.session.email} } : out);
  }
  if (url.pathname === '/__michael/auth/me' && req.method === 'GET') {
    const session = authSession(req);
    return json(res, session ? 200 : 401, session ? { ok:true, account:{id:session.accountId,email:session.email}} : { ok:false, error:'unauthorized' });
  }

  // Stripe Issuing sandbox/live (real API when STRIPE_SECRET_KEY set)
  if (url.pathname === '/__michael/stripe/status' && req.method === 'GET') {
    return json(res, 200, { ok:true, configured: !!stripe, mode: stripe ? stripe.mode() : 'not_configured', webhookConfigured: !!stripeWebhookSecret, message: stripe ? 'Stripe Issuing connected (sandbox/live by key).' : 'Set STRIPE_SECRET_KEY (sk_test_... or sk_live_...) to connect Stripe Issuing.' });
  }
  if (url.pathname === '/__michael/stripe/balance' && req.method === 'GET') {
    if (!stripe) return json(res, 400, { ok:false, error:'stripe_not_configured' });
    const out = await stripe.balance(); return json(res, out.ok?200:400, out);
  }
  if (url.pathname === '/__michael/stripe/test-authorization' && req.method === 'POST') {
    if (!stripe) return json(res, 400, { ok:false, error:'stripe_not_configured' });
    const body = await readJson(req);
    if (stripe.mode() !== 'sandbox') return json(res, 400, { ok:false, error:'test_authorization_requires_sk_test' });
    const out = await stripe.createTestAuthorization({ card: String(body.card||''), amount: Number(body.amount||0), currency: String(body.currency||'usd') });
    return json(res, out.ok?200:400, out);
  }
  if (url.pathname === '/__michael/stripe/webhook' && req.method === 'POST') {
    const chunks: Buffer[] = []; for await (const c of req) chunks.push(Buffer.from(c));
    const payload = Buffer.concat(chunks).toString('utf8');
    if (!stripe) return json(res, 400, { ok:false, error:'stripe_not_configured' });
    const sig = req.headers['stripe-signature']; const v = stripe.verifyWebhookSignature(payload, Array.isArray(sig)?sig[0]:sig);
    if (!v.ok) return json(res, 400, { ok:false, error:v.error });
    const event = JSON.parse(payload);
    // Real integration point: forward issuing_authorization.request to Michael approval flow.
    return json(res, 200, { ok:true, received:true, type: event.type, id: event.id });
  }

  if (url.pathname === '/' || url.pathname === '/landing') { res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); res.end(landingHtml); return; }
  if (url.pathname === '/demo') { res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); res.end(landingDemoHtml); return; }
  if (url.pathname === '/admin') { res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); res.end(adminHtml); return; }
  if (url.pathname === '/app' || url.pathname === '/app/') { res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); res.end(appHtml); return; }
  if (url.pathname === '/michael-logo.png' || url.pathname === '/michael-192.png') {
    const name = url.pathname.slice(1);
    try { const data = readFileSync(resolve(assetsDir, name)); res.writeHead(200, { 'content-type': 'image/png' }); res.end(data); return; } catch {}
  }
  res.writeHead(404); res.end('not found');
});
await new Promise<void>(r => ui.listen(Number(process.env.MICHAEL_UI_PORT||8788), '0.0.0.0', r));

const token = await signToken({
  v: 1, iss: 'michael-demo', sub: 'agent-demo', aud: 'merchant:api', budget_max: 1000, per_tx_max: 200, approve_over: 100, allow: ['merchant.example'], expires: Math.floor(Date.now() / 1000) + 3600, nonce: 'demo-nonce-' + Date.now(), purpose: 'demo mandate',
}, privateKey);

console.log('Michael service running');
console.log('Landing: http://0.0.0.0:8788/');
console.log('Admin:   http://0.0.0.0:8788/admin');
console.log('App:     http://0.0.0.0:8788/app');
console.log('Proxy:   http://127.0.0.1:8787  (HttpApproval enabled)');
console.log('Auth:    POST /__michael/auth/register|login  GET /__michael/auth/me');
console.log('Stripe:  GET /__michael/stripe/status (set STRIPE_SECRET_KEY for sandbox/live)');
console.log('Token:   ' + token);
