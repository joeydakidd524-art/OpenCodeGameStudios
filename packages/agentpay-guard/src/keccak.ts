/**
 * Pure TypeScript Keccak-256 (the original Keccak padding used by Ethereum,
 * not NIST SHA3-256). Kept dependency-free so the package runs on bare Node.
 */

const MASK64 = (1n << 64n) - 1n;

const ROUND_CONSTANTS: readonly bigint[] = [
  0x0000000000000001n, 0x0000000000008082n, 0x800000000000808an, 0x8000000080008000n,
  0x000000000000808bn, 0x0000000080000001n, 0x8000000080008081n, 0x8000000000008009n,
  0x000000000000008an, 0x0000000000000088n, 0x0000000080008009n, 0x000000008000000an,
  0x000000008000808bn, 0x800000000000008bn, 0x8000000000008089n, 0x8000000000008003n,
  0x8000000000008002n, 0x8000000000000080n, 0x000000000000800an, 0x800000008000000an,
  0x8000000080008081n, 0x8000000000008080n, 0x0000000080000001n, 0x8000000080008008n,
];

// r[x][y] rotation offsets.
const ROTATIONS: readonly (readonly number[])[] = [
  [0, 36, 3, 41, 18],
  [1, 44, 10, 45, 2],
  [62, 6, 43, 15, 61],
  [28, 55, 25, 21, 56],
  [27, 20, 39, 8, 14],
];

const RATE = 136; // 1088-bit rate for Keccak-256

function rotl(value: bigint, shift: number): bigint {
  if (shift === 0) return value;
  const n = BigInt(shift);
  return ((value << n) | (value >> (64n - n))) & MASK64;
}

function keccakF1600(state: bigint[]): void {
  for (let round = 0; round < 24; round += 1) {
    // Theta
    const c: bigint[] = new Array<bigint>(5);
    for (let x = 0; x < 5; x += 1) {
      c[x] = state[x] ^ state[x + 5] ^ state[x + 10] ^ state[x + 15] ^ state[x + 20];
    }
    for (let x = 0; x < 5; x += 1) {
      const d = c[(x + 4) % 5] ^ rotl(c[(x + 1) % 5], 1);
      for (let y = 0; y < 5; y += 1) {
        state[x + 5 * y] ^= d;
      }
    }

    // Rho and Pi
    const b: bigint[] = new Array<bigint>(25).fill(0n);
    for (let x = 0; x < 5; x += 1) {
      for (let y = 0; y < 5; y += 1) {
        const nextX = y;
        const nextY = (2 * x + 3 * y) % 5;
        b[nextX + 5 * nextY] = rotl(state[x + 5 * y], ROTATIONS[x][y]);
      }
    }

    // Chi
    for (let x = 0; x < 5; x += 1) {
      for (let y = 0; y < 5; y += 1) {
        state[x + 5 * y] =
          b[x + 5 * y] ^ (~b[((x + 1) % 5) + 5 * y] & MASK64 & b[((x + 2) % 5) + 5 * y]);
      }
    }

    // Iota
    state[0] ^= ROUND_CONSTANTS[round];
  }
}

/** Compute the Ethereum Keccak-256 digest of a byte array. */
export function keccak256(input: Uint8Array): Uint8Array {
  const state: bigint[] = new Array<bigint>(25).fill(0n);

  const paddedLength = Math.ceil((input.length + 1) / RATE) * RATE;
  const padded = new Uint8Array(paddedLength);
  padded.set(input);
  padded[input.length] ^= 0x01;
  padded[paddedLength - 1] ^= 0x80;

  for (let offset = 0; offset < paddedLength; offset += RATE) {
    const block = padded.subarray(offset, offset + RATE);
    for (let lane = 0; lane < RATE / 8; lane += 1) {
      let value = 0n;
      for (let byte = 0; byte < 8; byte += 1) {
        value |= BigInt(block[lane * 8 + byte]) << BigInt(8 * byte);
      }
      state[lane] ^= value;
    }
    keccakF1600(state);
  }

  const output = new Uint8Array(32);
  for (let lane = 0; lane < 4; lane += 1) {
    let value = state[lane];
    for (let byte = 0; byte < 8; byte += 1) {
      output[lane * 8 + byte] = Number(value & 0xffn);
      value >>= 8n;
    }
  }
  return output;
}

export function keccak256utf8(text: string): Uint8Array {
  return keccak256(new TextEncoder().encode(text));
}

export function toHex(bytes: Uint8Array): string {
  let hex = '';
  for (const byte of bytes) hex += byte.toString(16).padStart(2, '0');
  return hex;
}

export function keccak256Hex(input: Uint8Array | string): string {
  const bytes = typeof input === 'string' ? new TextEncoder().encode(input) : input;
  return toHex(keccak256(bytes));
}
