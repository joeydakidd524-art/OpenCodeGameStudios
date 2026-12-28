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
} from '../src/index.ts';

const __dirname = dirname(fileURLToPath(import.meta.url));
const adminHtml = readFileSync(resolve(__dirname, '../../apps/michael-admin/index.html'), 'utf8');
const appHtml = readFileSync(resolve(__dirname, '../../apps/agentpay-guard-android/app/src/main/assets/index.html'), 'utf8');

const { publicKey, privateKey } = await generateKeyPair();
const ledger = new MockLedger('agent-wallet', 10_000);
const store = new SpendStore();
const receipts = new ReceiptLog();
const approval = new HttpApproval(5 * 60_000);

const upstream = createServer((req, res) => {
  res.writeHead(200, { 'content-type': 'application/json' });
  res.end(JSON.stringify({ ok: true, path: req.url, message: 'paid resource delivered' }));
});
await new Promise<void>(r => upstream.listen(8789, '127.0.0.1', r));

const proxy = createPaymentProxy({
  upstream: 'http://127.0.0.1:8789',
  publicKey,
  ledger,
  spendStore: store,
  receiptLog: receipts,
  approvalHandler: approval,
  scope: 'merchant:api',
});
await new Promise<void>(r => proxy.listen(8787, '127.0.0.1', r));

const assetsDir = resolve(__dirname, '../../apps/agentpay-guard-android/app/src/main/assets');
const ui = createServer((req, res) => {
  const url = new URL(req.url || '/', 'http://127.0.0.1');
  if (url.pathname === '/' || url.pathname === '/admin') {
    res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
    res.end(adminHtml);
    return;
  }
  if (url.pathname === '/app' || url.pathname === '/app/') {
    res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' });
    res.end(appHtml);
    return;
  }
  if (url.pathname === '/michael-logo.png' || url.pathname === '/michael-192.png') {
    const name = url.pathname.slice(1);
    try {
      const data = readFileSync(resolve(assetsDir, name));
      res.writeHead(200, { 'content-type': 'image/png' });
      res.end(data);
      return;
    } catch {}
  }
  res.writeHead(404); res.end('not found');
});
await new Promise<void>(r => ui.listen(8788, '127.0.0.1', r));

const token = await signToken({
  v: 1,
  iss: 'michael-demo',
  sub: 'agent-demo',
  aud: 'merchant:api',
  budget_max: 1000,
  per_tx_max: 200,
  approve_over: 100,
  allow: ['merchant.example'],
  expires: Math.floor(Date.now() / 1000) + 3600,
  nonce: 'demo-nonce-' + Date.now(),
  purpose: 'demo mandate',
}, privateKey);

console.log('Michael demo running');
console.log('Admin:  http://127.0.0.1:8788/admin');
console.log('App:    http://127.0.0.1:8788/app');
console.log('Proxy:  http://127.0.0.1:8787  (HttpApproval enabled)');
console.log('Token:  ' + token);
