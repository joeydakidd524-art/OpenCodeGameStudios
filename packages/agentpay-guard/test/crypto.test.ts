import test from 'node:test';
import assert from 'node:assert/strict';
import { keccak256, keccak256Hex, keccak256utf8, toHex } from '../src/keccak.ts';
import {
  addressFromPrivateKey,
  parsePrivateKey,
  parseSignature,
  recoverAddress,
  sameAddress,
  signHash,
  signatureToHex,
  verifySignature,
} from '../src/secp256k1.ts';
import {
  eip3009TypedData,
  eip712Digest,
  recoverTypedDataAddress,
  signTypedData,
  type Eip712TypedData,
} from '../src/eip712.ts';

const KEY_1 = '0x0000000000000000000000000000000000000000000000000000000000000001';
const KEY_2 = '0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318';
const HALF_N = 0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141n >> 1n;

test('keccak256 matches known Ethereum vectors', () => {
  assert.equal(
    keccak256Hex(''),
    'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470',
  );
  assert.equal(
    keccak256Hex('abc'),
    '4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45',
  );
  assert.equal(
    keccak256Hex('hello'),
    '1c8aff950685c2ed4bc3174f3472287b56d9517b9c948127319a09a7a36deac8',
  );
  assert.equal(keccak256(new Uint8Array()).length, 32);
  assert.deepEqual(keccak256utf8('abc'), keccak256(new TextEncoder().encode('abc')));
});

test('derives canonical Ethereum addresses from private keys', () => {
  assert.ok(sameAddress(addressFromPrivateKey(KEY_1), '0x7E5F4552091A69125d5DfCb7b8C2659029395Bdf'));
  assert.ok(sameAddress(addressFromPrivateKey(KEY_2), '0x2c7536E3605D9C16a7a3D7b1898e529396a65c23'));
  assert.throws(() => parsePrivateKey('0x1234'));
  assert.throws(() => parsePrivateKey('not-hex'));
});

test('signs and recovers hashes with RFC 6979 low-s signatures', () => {
  const digest = keccak256utf8('agentpay-guard test message');
  const primeKey = parsePrivateKey(KEY_2);
  const signature = signHash(digest, primeKey);
  assert.ok(signature.s <= HALF_N);
  const hex = signatureToHex(signature);
  assert.equal(hex.length, 132);
  assert.equal(verifySignature(digest, hex, addressFromPrivateKey(KEY_2)), true);
  assert.equal(verifySignature(digest, hex, addressFromPrivateKey(KEY_1)), false);
  assert.ok(sameAddress(recoverAddress(digest, hex), addressFromPrivateKey(KEY_2)));

  // Deterministic (RFC 6979): signing the same digest twice yields the same bytes.
  const repeated = signHash(digest, primeKey);
  assert.equal(signatureToHex(repeated), hex);

  // A one-byte change in the digest recovers a different address.
  const tampered = new Uint8Array(digest);
  tampered[0] ^= 0x01;
  assert.ok(!sameAddress(recoverAddress(tampered, hex), addressFromPrivateKey(KEY_2)));
});

test('parseSignature accepts both raw and EIP-155-style recovery bytes', () => {
  const digest = keccak256utf8('recovery byte');
  const signature = signHash(digest, parsePrivateKey(KEY_1));
  const hex = signatureToHex(signature);
  const v = parseInt(hex.slice(-2), 16);
  const raw = `${hex.slice(0, -2)}${(v >= 27 ? v - 27 : v).toString(16).padStart(2, '0')}`;
  assert.equal(parseSignature(raw).recid, signature.recid);
  assert.equal(recoverAddress(digest, raw), addressFromPrivateKey(KEY_1));
});

const MAIL_TYPED_DATA: Eip712TypedData = {
  domain: {
    name: 'Ether Mail',
    version: '1',
    chainId: 1,
    verifyingContract: '0xCcCCccccCCCCcCCCCCCcCcCccCcCCCcCcccccccC',
  },
  types: {
    Person: [
      { name: 'name', type: 'string' },
      { name: 'wallet', type: 'address' },
    ],
    Mail: [
      { name: 'from', type: 'Person' },
      { name: 'to', type: 'Person' },
      { name: 'contents', type: 'string' },
    ],
  },
  primaryType: 'Mail',
  message: {
    from: { name: 'Cow', wallet: '0xCD2a3d9F938E13CD947Ec05AbC7FE734Df8DD826' },
    to: { name: 'Bob', wallet: '0xbBbBBBBbbBBBbbbBbbBbbbbBBbBbbbbBbBbbBBbB' },
    contents: 'Hello, Bob!',
  },
};

test('EIP-712 digest matches the canonical Mail example and recovers a known signer', () => {
  const digest = eip712Digest(MAIL_TYPED_DATA);
  assert.equal(toHex(digest), 'be609aee343fb3c4b28e1df9e632fca64fcfaede20f02e86244efddf30957bd2');
  const knownSignature =
    '0x4355c47d63924e8a72e509b65029052eb6c299d53a04e167c5775fd466751c9d07299936d304c153f6443dfa05f40ff007d72911b6f72307f996231605b915621c';
  assert.ok(
    sameAddress(
      recoverTypedDataAddress(MAIL_TYPED_DATA, knownSignature),
      '0xCD2a3d9F938E13CD947Ec05AbC7FE734Df8DD826',
    ),
  );
});

test('signTypedData round-trips to the signing key and is deterministic', () => {
  const first = signTypedData(KEY_2, MAIL_TYPED_DATA);
  const second = signTypedData(KEY_2, MAIL_TYPED_DATA);
  assert.equal(first, second);
  assert.ok(sameAddress(recoverTypedDataAddress(MAIL_TYPED_DATA, first), addressFromPrivateKey(KEY_2)));
});

test('EIP-3009 transferWithAuthorization digest matches the x402 spec example', () => {
  const typedData = eip3009TypedData(
    {
      name: 'USDC',
      version: '2',
      chainId: 84532,
      verifyingContract: '0x036CbD53842c5426634e7929541eC2318f3dCF7e',
    },
    {
      from: '0x857b06519E91e3A54538791bDbb0E22373e36b66',
      to: '0x209693Bc6afc0C5328bA36FaF03C514EF312287C',
      value: '10000',
      validAfter: '1740672089',
      validBefore: '1740672154',
      nonce: '0xf3746613c2d920b5fdabc0856f2aeb2d4f88ee6037b8cc5d04a71a4462f13480',
    },
  );
  assert.equal(
    toHex(eip712Digest(typedData)),
    'f256992871671abcb27ff92885a7afa46218724e5fc0bac35d050115aa1d22e6',
  );
  const signature =
    '0x2d6a7588d6acca505cbf0d9a4a227e0c52c6c34008c8e8986a1283259764173608a2ce6496642e377d6da8dbbf5836e9bd15092f9ecab05ded3d6293af148b571c';
  assert.ok(
    sameAddress(
      recoverTypedDataAddress(typedData, signature),
      '0x857b06519E91e3A54538791bDbb0E22373e36b66',
    ),
  );
});
