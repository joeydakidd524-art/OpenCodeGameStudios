/**
 * Minimal pure TypeScript secp256k1 for Ethereum-style keys and signatures.
 * Uses node:crypto only for HMAC-SHA256 (RFC 6979) and randomness.
 */
import { createHmac, randomBytes } from 'node:crypto';
import { keccak256, toHex } from './keccak.ts';

const P = 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffefffffc2fn;
const N = 0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141n;
const HALF_N = N >> 1n;
const GX = 0x79be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798n;
const GY = 0x483ada7726a3c4655da4fbfc0e1108a8fd17b448a68554199c47d08ffb10d4b8n;

export interface Point {
  x: bigint;
  y: bigint;
}

export interface EcdsaSignature {
  r: bigint;
  s: bigint;
  /** Recovery id, 0 or 1 for practical signatures (2/3 theoretically possible). */
  recid: number;
}

function mod(a: bigint, m: bigint = P): bigint {
  const result = a % m;
  return result >= 0n ? result : result + m;
}

function modPow(base: bigint, exponent: bigint, m: bigint = P): bigint {
  let result = 1n;
  let b = mod(base, m);
  let e = exponent;
  while (e > 0n) {
    if (e & 1n) result = (result * b) % m;
    b = (b * b) % m;
    e >>= 1n;
  }
  return result;
}

function modInv(a: bigint, m: bigint = P): bigint {
  const value = mod(a, m);
  if (value === 0n) throw new Error('Cannot invert zero');
  return modPow(value, m - 2n, m);
}

function pointAdd(a: Point | null, b: Point | null): Point | null {
  if (a === null) return b;
  if (b === null) return a;
  if (a.x === b.x) {
    if (mod(a.y + b.y) === 0n) return null;
    const slope = mod(3n * a.x * a.x * modInv(2n * a.y));
    const x = mod(slope * slope - 2n * a.x);
    const y = mod(slope * (a.x - x) - a.y);
    return { x, y };
  }
  const slope = mod((b.y - a.y) * modInv(b.x - a.x));
  const x = mod(slope * slope - a.x - b.x);
  const y = mod(slope * (a.x - x) - a.y);
  return { x, y };
}

function pointDouble(a: Point | null): Point | null {
  return pointAdd(a, a);
}

/** Scalar multiplication on secp256k1 (double-and-add). */
export function pointMul(point: Point | null, scalar: bigint): Point | null {
  let k = mod(scalar, N);
  if (k === 0n || point === null) return null;
  let result: Point | null = null;
  let addend: Point | null = point;
  while (k > 0n) {
    if (k & 1n) result = pointAdd(result, addend);
    addend = pointDouble(addend);
    k >>= 1n;
  }
  return result;
}

export function hexToBytes(hex: string): Uint8Array {
  const clean = hex.startsWith('0x') || hex.startsWith('0X') ? hex.slice(2) : hex;
  if (clean.length % 2 !== 0 || /[^0-9a-fA-F]/.test(clean)) {
    throw new Error('Invalid hex string');
  }
  const bytes = new Uint8Array(clean.length / 2);
  for (let i = 0; i < bytes.length; i += 1) {
    bytes[i] = Number.parseInt(clean.slice(i * 2, i * 2 + 2), 16);
  }
  return bytes;
}

export function bytesToHex(bytes: Uint8Array): string {
  return `0x${toHex(bytes)}`;
}

export function bytesToBigInt(bytes: Uint8Array): bigint {
  let value = 0n;
  for (const byte of bytes) value = (value << 8n) | BigInt(byte);
  return value;
}

export function bigIntToBytes32(value: bigint): Uint8Array {
  const hex = value.toString(16).padStart(64, '0');
  return hexToBytes(hex);
}

export function parsePrivateKey(privateKey: string | Uint8Array): bigint {
  const bytes = typeof privateKey === 'string' ? hexToBytes(privateKey) : privateKey;
  if (bytes.length !== 32) throw new Error('Private key must be 32 bytes');
  const value = bytesToBigInt(bytes);
  if (value < 1n || value >= N) throw new Error('Private key is out of range');
  return value;
}

export function generatePrivateKey(): string {
  for (;;) {
    const candidate = randomBytes(32);
    const value = bytesToBigInt(candidate);
    if (value >= 1n && value < N) return `0x${toHex(candidate)}`;
  }
}

export function publicKeyPoint(privateKey: bigint): Point {
  const point = pointMul({ x: GX, y: GY }, privateKey);
  if (!point) throw new Error('Invalid private key');
  return point;
}

export function getUncompressedPublicKey(privateKey: string | Uint8Array): Uint8Array {
  const point = publicKeyPoint(parsePrivateKey(privateKey));
  const out = new Uint8Array(65);
  out[0] = 0x04;
  out.set(bigIntToBytes32(point.x), 1);
  out.set(bigIntToBytes32(point.y), 33);
  return out;
}

export function getCompressedPublicKey(privateKey: string | Uint8Array): Uint8Array {
  const point = publicKeyPoint(parsePrivateKey(privateKey));
  const out = new Uint8Array(33);
  out[0] = (point.y & 1n) === 0n ? 0x02 : 0x03;
  out.set(bigIntToBytes32(point.x), 1);
  return out;
}

function toChecksumAddress(rawLowerHex: string): string {
  const lowercase = rawLowerHex.toLowerCase().replace(/^0x/, '');
  const hash = toHex(keccak256(new TextEncoder().encode(lowercase)));
  let out = '0x';
  for (let i = 0; i < lowercase.length; i += 1) {
    const char = lowercase[i];
    if (char >= 'a' && char <= 'f' && Number.parseInt(hash[i], 16) >= 8) {
      out += char.toUpperCase();
    } else {
      out += char;
    }
  }
  return out;
}

/** Derive an EIP-55 checksummed Ethereum address from a public key point. */
export function addressFromPoint(point: Point): string {
  const x = bigIntToBytes32(point.x);
  const y = bigIntToBytes32(point.y);
  const combined = new Uint8Array(64);
  combined.set(x, 0);
  combined.set(y, 32);
  const digest = keccak256(combined);
  return toChecksumAddress(toHex(digest.subarray(12)));
}

export function addressFromPrivateKey(privateKey: string | Uint8Array): string {
  return addressFromPoint(publicKeyPoint(parsePrivateKey(privateKey)));
}

export function isAddress(value: string): boolean {
  return /^0x[0-9a-fA-F]{40}$/.test(value);
}

export function sameAddress(a: string, b: string): boolean {
  return a.toLowerCase() === b.toLowerCase();
}

function hmacSha256(key: Uint8Array, ...parts: Uint8Array[]): Uint8Array {
  const hmac = createHmac('sha256', key);
  for (const part of parts) hmac.update(part);
  return new Uint8Array(hmac.digest());
}

function concatBytes(...arrays: Uint8Array[]): Uint8Array {
  const total = arrays.reduce((sum, item) => sum + item.length, 0);
  const out = new Uint8Array(total);
  let offset = 0;
  for (const item of arrays) {
    out.set(item, offset);
    offset += item.length;
  }
  return out;
}

/** RFC 6979 deterministic nonce generator for secp256k1 + SHA-256. */
function* rfc6979Nonces(privateKey: bigint, hash: Uint8Array): Generator<bigint> {
  const x = bigIntToBytes32(privateKey);
  const z = bytesToBigInt(hash) % N;
  const h1 = bigIntToBytes32(z);
  const zero = new Uint8Array([0x00]);
  const one = new Uint8Array([0x01]);
  let v = new Uint8Array(32).fill(0x01);
  let k = new Uint8Array(32).fill(0x00);
  k = hmacSha256(k, v, zero, x, h1);
  v = hmacSha256(k, v);
  k = hmacSha256(k, v, one, x, h1);
  v = hmacSha256(k, v);
  for (;;) {
    v = hmacSha256(k, v);
    const candidate = bytesToBigInt(v);
    if (candidate >= 1n && candidate < N) yield candidate;
    k = hmacSha256(k, v, zero);
    v = hmacSha256(k, v);
  }
}

/** Sign a 32-byte digest. Returns low-s signature with recovery id. */
export function signHash(hash: Uint8Array, privateKey: bigint | string | Uint8Array): EcdsaSignature {
  if (hash.length !== 32) throw new Error('Hash must be 32 bytes');
  const priv = typeof privateKey === 'bigint' ? privateKey : parsePrivateKey(privateKey);
  if (priv < 1n || priv >= N) throw new Error('Private key is out of range');
  const z = bytesToBigInt(hash) % N;
  for (const k of rfc6979Nonces(priv, hash)) {
    const point = pointMul({ x: GX, y: GY }, k);
    if (!point) continue;
    const r = point.x % N;
    if (r === 0n) continue;
    let s = mod(modInv(k, N) * mod(z + r * priv, N), N);
    if (s === 0n) continue;
    let recid = (point.y & 1n) === 0n ? 0 : 1;
    if (point.x >= N) recid += 2;
    if (s > HALF_N) {
      s = N - s;
      recid ^= 1;
    }
    return { r, s, recid };
  }
  throw new Error('Unable to produce signature');
}

/** Encode a signature as 65-byte r||s||v hex with v = 27 + recid. */
export function signatureToHex(signature: EcdsaSignature): string {
  return bytesToHex(
    concatBytes(
      bigIntToBytes32(signature.r),
      bigIntToBytes32(signature.s),
      new Uint8Array([27 + signature.recid]),
    ),
  );
}

export interface ParsedSignature {
  r: bigint;
  s: bigint;
  recid: number;
}

export function parseSignature(signatureHex: string): ParsedSignature {
  const bytes = hexToBytes(signatureHex);
  if (bytes.length !== 65) throw new Error('Signature must be 65 bytes');
  const r = bytesToBigInt(bytes.subarray(0, 32));
  const s = bytesToBigInt(bytes.subarray(32, 64));
  let v = bytes[64];
  if (v === 0 || v === 1) {
    v += 27;
  }
  if (v < 27 || v > 30) throw new Error('Unsupported signature recovery byte');
  return { r, s, recid: v - 27 };
}

/** Recover the signer public key point from a digest and signature. */
export function recoverPublicKey(
  hash: Uint8Array,
  signature: EcdsaSignature | ParsedSignature,
): Point {
  if (hash.length !== 32) throw new Error('Hash must be 32 bytes');
  const { r, s, recid } = signature;
  if (r < 1n || r >= N || s < 1n || s >= N) throw new Error('Invalid signature values');
  const x = recid >= 2 ? r + N : r;
  if (x >= P) throw new Error('Invalid recovery id');
  const ySquared = mod(modPow(x, 3n) + 7n);
  let y = modPow(ySquared, (P + 1n) >> 2n);
  if (mod(y * y) !== ySquared) throw new Error('Point is not on curve');
  if (Number(y & 1n) !== (recid & 1)) y = P - y;
  const rPoint: Point = { x, y };
  const z = bytesToBigInt(hash) % N;
  const rInv = modInv(r, N);
  const sR = pointMul(rPoint, s);
  const zG = pointMul({ x: GX, y: GY }, z);
  const negZG: Point | null = zG ? { x: zG.x, y: mod(-zG.y) } : null;
  const sum = pointAdd(sR, negZG);
  const q = pointMul(sum, rInv);
  if (!q) throw new Error('Unable to recover public key');
  return q;
}

/** Verify an Ethereum-style 65-byte signature against an address. */
export function verifySignature(
  hash: Uint8Array,
  signatureHex: string,
  expectedAddress: string,
): boolean {
  try {
    const parsed = parseSignature(signatureHex);
    const point = recoverPublicKey(hash, parsed);
    return sameAddress(addressFromPoint(point), expectedAddress);
  } catch {
    return false;
  }
}

export function recoverAddress(hash: Uint8Array, signatureHex: string): string {
  const parsed = parseSignature(signatureHex);
  const point = recoverPublicKey(hash, parsed);
  return addressFromPoint(point);
}
