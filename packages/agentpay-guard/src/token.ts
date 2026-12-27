import {
  createPrivateKey,
  createPublicKey,
  generateKeyPairSync,
  sign,
  verify,
  type KeyObject,
} from 'node:crypto';
import { canonicalJson } from './canonical.ts';

/** Ed25519 key as a PEM string or an already-parsed KeyObject. */
export type KeyLike = KeyObject | string;

/**
 * Scoped spend token claims. All amounts are integer base units of the
 * settlement asset (for example USDC micro-units).
 */
export interface SpendTokenClaims {
  v: 1;
  /** Issuer label / key id. */
  iss: string;
  /** Agent identifier. */
  sub: string;
  /** Payment proxy scope this token is valid for. */
  aud: string;
  /** Total budget cap across the token's lifetime. */
  budget_max: number;
  /** Maximum amount for a single payment. */
  per_tx_max: number;
  /** Allowed merchants (also usable as host allowlist). */
  allow: string[];
  /** Optional merchant blocklist. */
  deny?: string[];
  /** Payments above this amount require human approval. */
  approve_over: number;
  /** Expiry as unix seconds. */
  expires: number;
  /** Unique token id; also the spend-state bucket key. */
  nonce: string;
  /** Optional free-text task reference for audit. */
  purpose?: string;
}

export class TokenError extends Error {
  code: string;

  constructor(code: string, message: string) {
    super(message);
    this.name = 'TokenError';
    this.code = code;
  }
}

export function generateKeyPair(): { publicKey: string; privateKey: string } {
  const { publicKey, privateKey } = generateKeyPairSync('ed25519');
  return {
    publicKey: publicKey.export({ type: 'spki', format: 'pem' }).toString(),
    privateKey: privateKey.export({ type: 'pkcs8', format: 'pem' }).toString(),
  };
}

function toPrivateKey(key: KeyLike): KeyObject {
  return typeof key === 'string' ? createPrivateKey(key) : key;
}

function toPublicKey(key: KeyLike): KeyObject {
  return typeof key === 'string' ? createPublicKey(key) : key;
}

function isNonNegativeSafeInt(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;
}

export function validateClaims(claims: SpendTokenClaims): void {
  if (!claims || typeof claims !== 'object') {
    throw new TokenError('malformed_payload', 'Token payload must be an object');
  }
  if (claims.v !== 1) throw new TokenError('unsupported_version', 'Unsupported token version');
  if (typeof claims.iss !== 'string' || claims.iss.length === 0) {
    throw new TokenError('malformed_payload', 'Token iss must be a non-empty string');
  }
  if (typeof claims.sub !== 'string' || claims.sub.length === 0) {
    throw new TokenError('malformed_payload', 'Token sub must be a non-empty string');
  }
  if (typeof claims.aud !== 'string' || claims.aud.length === 0) {
    throw new TokenError('malformed_payload', 'Token aud must be a non-empty string');
  }
  if (!isNonNegativeSafeInt(claims.budget_max)) {
    throw new TokenError('malformed_payload', 'Token budget_max must be a non-negative integer');
  }
  if (!isNonNegativeSafeInt(claims.per_tx_max)) {
    throw new TokenError('malformed_payload', 'Token per_tx_max must be a non-negative integer');
  }
  if (!isNonNegativeSafeInt(claims.approve_over)) {
    throw new TokenError('malformed_payload', 'Token approve_over must be a non-negative integer');
  }
  if (!Array.isArray(claims.allow) || claims.allow.some((item) => typeof item !== 'string')) {
    throw new TokenError('malformed_payload', 'Token allow must be an array of strings');
  }
  if (
    claims.deny !== undefined &&
    (!Array.isArray(claims.deny) || claims.deny.some((item) => typeof item !== 'string'))
  ) {
    throw new TokenError('malformed_payload', 'Token deny must be an array of strings');
  }
  if (typeof claims.expires !== 'number' || !Number.isFinite(claims.expires) || claims.expires <= 0) {
    throw new TokenError('malformed_payload', 'Token expires must be a positive unix timestamp');
  }
  if (typeof claims.nonce !== 'string' || claims.nonce.length === 0) {
    throw new TokenError('malformed_payload', 'Token nonce must be a non-empty string');
  }
  if (claims.purpose !== undefined && typeof claims.purpose !== 'string') {
    throw new TokenError('malformed_payload', 'Token purpose must be a string');
  }
}

/** Sign token claims into `base64url(payload).base64url(signature)`. */
export function signToken(claims: SpendTokenClaims, privateKey: KeyLike): string {
  validateClaims(claims);
  const payload = Buffer.from(canonicalJson(claims), 'utf8').toString('base64url');
  const signature = sign(null, Buffer.from(payload, 'utf8'), toPrivateKey(privateKey)).toString(
    'base64url',
  );
  return `${payload}.${signature}`;
}

/** Verify signature and schema, returning the claims. Throws TokenError. */
export function verifyToken(token: string, publicKey: KeyLike): SpendTokenClaims {
  if (typeof token !== 'string') {
    throw new TokenError('malformed_token', 'Token must be a string');
  }
  const parts = token.split('.');
  if (parts.length !== 2 || parts[0].length === 0 || parts[1].length === 0) {
    throw new TokenError('malformed_token', 'Token must have the form payload.signature');
  }
  const [payload, signature] = parts;
  let valid = false;
  try {
    valid = verify(
      null,
      Buffer.from(payload, 'utf8'),
      toPublicKey(publicKey),
      Buffer.from(signature, 'base64url'),
    );
  } catch {
    valid = false;
  }
  if (!valid) {
    throw new TokenError('bad_signature', 'Token signature is invalid');
  }
  let claims: SpendTokenClaims;
  try {
    claims = JSON.parse(Buffer.from(payload, 'base64url').toString('utf8')) as SpendTokenClaims;
  } catch {
    throw new TokenError('malformed_payload', 'Token payload is not valid JSON');
  }
  validateClaims(claims);
  return claims;
}
