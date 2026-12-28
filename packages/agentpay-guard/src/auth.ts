import { randomBytes, scryptSync, timingSafeEqual, createHmac } from 'node:crypto';
import { existsSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname } from 'node:path';

export interface Account { id: string; email: string; passwordHash: string; createdAt: number; }
export interface Session { token: string; accountId: string; email: string; createdAt: number; expiresAt: number; }

interface StoreShape { accounts: Account[]; }

export class AuthStore {
  accounts = new Map<string, Account>();
  sessions = new Map<string, Session>();
  filePath?: string;
  sessionSecret: string;
  constructor(filePath?: string, sessionSecret = process.env.MICHAEL_SESSION_SECRET || 'michael-dev-secret-change-me') {
    this.filePath = filePath;
    this.sessionSecret = sessionSecret;
    this.load();
  }
  load() {
    if (!this.filePath || !existsSync(this.filePath)) return;
    try {
      const data = JSON.parse(readFileSync(this.filePath, 'utf8')) as StoreShape;
      for (const a of data.accounts || []) this.accounts.set(a.email.toLowerCase(), a);
    } catch {}
  }
  save() {
    if (!this.filePath) return;
    mkdirSync(dirname(this.filePath), { recursive: true });
    writeFileSync(this.filePath, JSON.stringify({ accounts: [...this.accounts.values()] }, null, 2));
  }

  register(email: string, password: string): { ok: true; account: { id: string; email: string } } | { ok: false; error: string } {
    email = email.trim().toLowerCase();
    if (!email || !email.includes('@')) return { ok: false, error: 'invalid_email' };
    if (!password || password.length < 8) return { ok: false, error: 'password_too_short' };
    if (this.accounts.has(email)) return { ok: false, error: 'account_exists' };
    const salt = randomBytes(16).toString('hex');
    const hash = scryptSync(password, salt, 32).toString('hex');
    const account: Account = { id: 'acct_' + randomBytes(8).toString('hex'), email, passwordHash: `${salt}:${hash}`, createdAt: Math.floor(Date.now()/1000) };
    this.accounts.set(email, account);
    this.save();
    return { ok: true, account: { id: account.id, email: account.email } };
  }

  login(email: string, password: string): { ok: true; session: Session } | { ok: false; error: string } {
    email = email.trim().toLowerCase();
    const account = this.accounts.get(email);
    if (!account) return { ok: false, error: 'invalid_credentials' };
    const [salt, expected] = account.passwordHash.split(':');
    const actual = scryptSync(password || '', salt || '', 32).toString('hex');
    try {
      const a = Buffer.from(actual,'hex'); const b = Buffer.from(expected||'','hex');
      if (a.length !== b.length || !timingSafeEqual(a,b)) return { ok: false, error: 'invalid_credentials' };
    } catch { return { ok: false, error: 'invalid_credentials' }; }
    const session = this.createSession(account);
    return { ok: true, session };
  }

  createSession(account: Account): Session {
    const payload = `${account.id}.${Date.now()}.${randomBytes(12).toString('hex')}`;
    const sig = createHmac('sha256', this.sessionSecret).update(payload).digest('hex');
    const token = Buffer.from(`${payload}.${sig}`).toString('base64url');
    const session: Session = { token, accountId: account.id, email: account.email, createdAt: Math.floor(Date.now()/1000), expiresAt: Math.floor(Date.now()/1000) + 30*24*3600 };
    this.sessions.set(token, session);
    return session;
  }

  verifySession(token: string | undefined | null): Session | null {
    if (!token) return null;
    const existing = this.sessions.get(token);
    if (existing && existing.expiresAt > Math.floor(Date.now()/1000)) return existing;
    // stateless verify
    try {
      const raw = Buffer.from(token, 'base64url').toString('utf8');
      const idx = raw.lastIndexOf('.');
      if (idx < 0) return null;
      const payload = raw.slice(0, idx); const sig = raw.slice(idx+1);
      const expected = createHmac('sha256', this.sessionSecret).update(payload).digest('hex');
      const a=Buffer.from(sig,'hex'); const b=Buffer.from(expected,'hex');
      if (a.length!==b.length || !timingSafeEqual(a,b)) return null;
      const [accountId] = payload.split('.');
      const account = [...this.accounts.values()].find(a=>a.id===accountId);
      if (!account) return null;
      const session: Session = { token, accountId: account.id, email: account.email, createdAt: 0, expiresAt: Math.floor(Date.now()/1000)+3600 };
      this.sessions.set(token, session);
      return session;
    } catch { return null; }
  }
}
