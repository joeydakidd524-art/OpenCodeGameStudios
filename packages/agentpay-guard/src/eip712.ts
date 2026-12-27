/**
 * EIP-712 typed-data hashing/signing and EIP-3009 transferWithAuthorization
 * helpers. Built on the dependency-free keccak256 and secp256k1 modules.
 */
import { keccak256, toHex } from './keccak.ts';
import {
  bigIntToBytes32,
  bytesToBigInt,
  hexToBytes,
  parsePrivateKey,
  recoverAddress,
  signHash,
  signatureToHex,
  isAddress,
} from './secp256k1.ts';

export interface Eip712Field {
  name: string;
  type: string;
}

export type Eip712Types = Record<string, Eip712Field[]>;

export interface Eip712TypedData {
  domain: Record<string, unknown>;
  types: Eip712Types;
  primaryType: string;
  message: Record<string, unknown>;
}

const DOMAIN_FIELD_TYPES: Record<string, string> = {
  name: 'string',
  version: 'string',
  chainId: 'uint256',
  verifyingContract: 'address',
  salt: 'bytes32',
};

const DOMAIN_FIELD_ORDER = ['name', 'version', 'chainId', 'verifyingContract', 'salt'];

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

function encodeType(primaryType: string, types: Eip712Types): string {
  const referenced = new Set<string>();
  const collect = (typeName: string): void => {
    const fields = types[typeName];
    if (!fields) return;
    for (const field of fields) {
      const baseType = field.type.replace(/\[\d*\]$/, '');
      if (types[baseType] && !referenced.has(baseType)) {
        referenced.add(baseType);
        collect(baseType);
      }
    }
  };
  collect(primaryType);
  const ordered = [primaryType, ...Array.from(referenced).sort()];
  return ordered
    .map((typeName) => {
      const fields = types[typeName] ?? [];
      return `${typeName}(${fields.map((field) => `${field.type} ${field.name}`).join(',')})`;
    })
    .join('');
}

function typeHash(primaryType: string, types: Eip712Types): Uint8Array {
  return keccak256(new TextEncoder().encode(encodeType(primaryType, types)));
}

function padLeft32(bytes: Uint8Array): Uint8Array {
  if (bytes.length > 32) throw new Error('Value is larger than 32 bytes');
  const out = new Uint8Array(32);
  out.set(bytes, 32 - bytes.length);
  return out;
}

function padRight32(bytes: Uint8Array): Uint8Array {
  if (bytes.length > 32) throw new Error('Value is larger than 32 bytes');
  const out = new Uint8Array(32);
  out.set(bytes, 0);
  return out;
}

function encodeValue(
  type: string,
  value: unknown,
  types: Eip712Types,
): Uint8Array {
  if (types[type]) {
    return hashStruct(type, value as Record<string, unknown>, types);
  }
  if (type === 'string') {
    return keccak256(new TextEncoder().encode(String(value)));
  }
  if (type === 'bytes') {
    const hex = typeof value === 'string' ? value : bytesToHexLocal(value as Uint8Array);
    return keccak256(hexToBytes(hex));
  }
  if (type === 'address') {
    if (typeof value !== 'string' || !isAddress(value)) {
      throw new Error('Invalid EIP-712 address');
    }
    return padLeft32(hexToBytes(value));
  }
  if (type === 'bool') {
    return padLeft32(new Uint8Array([value ? 1 : 0]));
  }
  const intMatch = /^(u?int)(\d*)$/.exec(type);
  if (intMatch) {
    const signed = intMatch[1] === 'int';
    const bits = intMatch[2] ? Number(intMatch[2]) : 256;
    let numeric = BigInt(value as string | number | bigint);
    if (!signed && numeric < 0n) throw new Error('Negative value for unsigned integer');
    const limit = 1n << BigInt(bits);
    if (signed && (numeric >= limit >> 1n || numeric < -(limit >> 1n))) {
      throw new Error('Signed integer out of range');
    }
    if (!signed && numeric >= limit) throw new Error('Unsigned integer out of range');
    if (numeric < 0n) numeric += 1n << 256n;
    return bigIntToBytes32(numeric);
  }
  const fixedBytes = /^bytes(\d+)$/.exec(type);
  if (fixedBytes) {
    const size = Number(fixedBytes[1]);
    if (typeof value !== 'string') throw new Error('bytesN value must be hex string');
    const bytes = hexToBytes(value);
    if (bytes.length !== size) throw new Error(`Expected ${size} bytes for ${type}`);
    return padRight32(bytes);
  }
  throw new Error(`Unsupported EIP-712 type: ${type}`);
}

function bytesToHexLocal(bytes: Uint8Array): string {
  return `0x${toHex(bytes)}`;
}

function hashStruct(
  primaryType: string,
  data: Record<string, unknown>,
  types: Eip712Types,
): Uint8Array {
  const fields = types[primaryType];
  if (!fields) throw new Error(`Unknown EIP-712 type: ${primaryType}`);
  const parts: Uint8Array[] = [typeHash(primaryType, types)];
  for (const field of fields) {
    if (!(field.name in data)) {
      throw new Error(`Missing EIP-712 field: ${field.name}`);
    }
    if (field.type.endsWith(']')) {
      throw new Error('EIP-712 array fields are not supported');
    }
    parts.push(encodeValue(field.type, data[field.name], types));
  }
  return keccak256(concatBytes(...parts));
}

export function domainSeparator(domain: Record<string, unknown>): Uint8Array {
  const fields: Eip712Field[] = [];
  for (const name of DOMAIN_FIELD_ORDER) {
    if (domain[name] !== undefined) {
      fields.push({ name, type: DOMAIN_FIELD_TYPES[name] });
    }
  }
  return hashStruct('EIP712Domain', domain, { EIP712Domain: fields });
}

/** EIP-712 digest: keccak256(0x1901 || domainSeparator || hashStruct). */
export function eip712Digest(typedData: Eip712TypedData): Uint8Array {
  if (!typedData.types[typedData.primaryType]) {
    throw new Error(`Unknown primary type: ${typedData.primaryType}`);
  }
  const separator = domainSeparator(typedData.domain);
  const structHash = hashStruct(typedData.primaryType, typedData.message, typedData.types);
  return keccak256(concatBytes(new Uint8Array([0x19, 0x01]), separator, structHash));
}

export function signTypedData(privateKey: string | Uint8Array, typedData: Eip712TypedData): string {
  const digest = eip712Digest(typedData);
  const signature = signHash(digest, parsePrivateKey(privateKey));
  return signatureToHex(signature);
}

export function recoverTypedDataAddress(
  typedData: Eip712TypedData,
  signature: string,
): string {
  const digest = eip712Digest(typedData);
  return recoverAddress(digest, signature);
}

export interface Eip3009Domain {
  name: string;
  version: string;
  chainId: number;
  verifyingContract: string;
}

export interface Eip3009Authorization {
  from: string;
  to: string;
  value: string;
  validAfter: string;
  validBefore: string;
  nonce: string;
}

/** Build the EIP-712 typed data for USDC/EIP-3009 transferWithAuthorization. */
export function eip3009TypedData(
  domain: Eip3009Domain,
  authorization: Eip3009Authorization,
): Eip712TypedData {
  if (!isAddress(domain.verifyingContract)) throw new Error('Invalid verifyingContract');
  if (!isAddress(authorization.from) || !isAddress(authorization.to)) {
    throw new Error('Invalid authorization address');
  }
  if (!/^0x[0-9a-fA-F]{64}$/.test(authorization.nonce)) {
    throw new Error('Authorization nonce must be 32-byte hex');
  }
  return {
    domain: {
      name: domain.name,
      version: domain.version,
      chainId: domain.chainId,
      verifyingContract: domain.verifyingContract,
    },
    types: {
      EIP712Domain: [
        { name: 'name', type: 'string' },
        { name: 'version', type: 'string' },
        { name: 'chainId', type: 'uint256' },
        { name: 'verifyingContract', type: 'address' },
      ],
      TransferWithAuthorization: [
        { name: 'from', type: 'address' },
        { name: 'to', type: 'address' },
        { name: 'value', type: 'uint256' },
        { name: 'validAfter', type: 'uint256' },
        { name: 'validBefore', type: 'uint256' },
        { name: 'nonce', type: 'bytes32' },
      ],
    },
    primaryType: 'TransferWithAuthorization',
    message: {
      from: authorization.from,
      to: authorization.to,
      value: authorization.value,
      validAfter: authorization.validAfter,
      validBefore: authorization.validBefore,
      nonce: authorization.nonce,
    },
  };
}

export { bytesToBigInt };
