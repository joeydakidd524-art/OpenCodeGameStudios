#!/usr/bin/env node
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { generateKeyPair } from './token.ts';
import { verifyReceiptLog, type ReceiptEntry } from './receipt.ts';
import { addressFromPrivateKey, generatePrivateKey } from './secp256k1.ts';
import { X402Ledger, decodeX402Header } from './x402.ts';
import { HttpFacilitator } from './x402-facilitator.ts';
import { parsePaymentRequired } from './proxy.ts';
import type { X402PaymentRequiredV2, X402SettlementResponse } from './x402.ts';

const DEFAULT_FACILITATOR = 'https://x402.org/facilitator';
const DEFAULT_NETWORK = 'eip155:84532';

function usage(): void {
  console.log(`apg — AgentPay Guard CLI

Usage:
  apg keygen [--out <dir>]              Generate an Ed25519 issuer key pair (default .keys)
  apg verify <receipts.jsonl> --pubkey <public-key.pem>
                                        Verify a receipt log offline
  apg wallet new [--out <dir>]          Generate a secp256k1 payer wallet (default .keys/payer.key)
  apg wallet address [--key <path>]     Print the EVM address of a payer wallet
  apg x402 supported [--facilitator <url>]
                                        Show facilitator-supported x402 kinds
  apg x402 pay <url> --key <path> --max-amount <atomic>
        [--network <caip2>] [--facilitator <url>] [--dry-run]
                                        Pay an x402 v2 endpoint with EIP-3009 USDC
  apg help                              Show this help
`);
}

function flagValue(args: string[], flag: string): string | undefined {
  const index = args.indexOf(flag);
  if (index === -1) return undefined;
  return args[index + 1];
}

function hasFlag(args: string[], flag: string): boolean {
  return args.includes(flag);
}

function readPrivateKey(path: string): string {
  return readFileSync(path, 'utf8').trim();
}

const VALUE_FLAGS = new Set(['--key', '--max-amount', '--network', '--facilitator']);

function positionalArgs(args: string[]): string[] {
  const positional: string[] = [];
  for (let index = 0; index < args.length; index += 1) {
    const arg = args[index];
    if (VALUE_FLAGS.has(arg)) {
      index += 1;
      continue;
    }
    if (!arg.startsWith('--')) positional.push(arg);
  }
  return positional;
}

async function runPay(args: string[]): Promise<void> {
  const [url] = positionalArgs(args);
  if (!url) {
    console.error('Usage: apg x402 pay <url> --key <path> --max-amount <atomic> [--network <caip2>] [--dry-run]');
    process.exitCode = 2;
    return;
  }
  const keyPath = flagValue(args, '--key') ?? join('.keys', 'payer.key');
  const maxAmountRaw = flagValue(args, '--max-amount');
  if (!maxAmountRaw || !/^[0-9]+$/.test(maxAmountRaw)) {
    console.error('Refusing to pay without a numeric --max-amount (atomic units, e.g. 5000 for 0.005 USDC).');
    process.exitCode = 2;
    return;
  }
  const maxAmount = BigInt(maxAmountRaw);
  const network = flagValue(args, '--network') ?? DEFAULT_NETWORK;
  const dryRun = hasFlag(args, '--dry-run');
  const privateKey = readPrivateKey(keyPath);

  const first = await fetch(url);
  if (first.status !== 402) {
    console.log(JSON.stringify({ paid: false, status: first.status, body: (await first.text()).slice(0, 500) }));
    return;
  }
  const header = first.headers.get('payment-required');
  await first.arrayBuffer().catch(() => undefined);
  const terms = parsePaymentRequired(header, {
    selectRequirement: (required) => {
      const index = required.accepts.findIndex((entry) => entry.scheme === 'exact' && entry.network === network);
      return index === -1 ? undefined : index;
    },
  });
  if (!terms) {
    console.error('Could not parse PAYMENT-REQUIRED from 402 response.');
    process.exitCode = 1;
    return;
  }
  if (BigInt(terms.amount) > maxAmount) {
    console.error(
      `Refusing: endpoint asks ${terms.amount} atomic units, above --max-amount ${maxAmountRaw}.`,
    );
    process.exitCode = 1;
    return;
  }

  const ledger = new X402Ledger({ privateKey, network });
  const prepared = await ledger.prepare(terms);
  if (dryRun) {
    const payload = decodeX402Header<Record<string, unknown>>(prepared.headers['PAYMENT-SIGNATURE']);
    prepared.cancel();
    console.log(
      JSON.stringify(
        {
          dryRun: true,
          amount: terms.amount,
          asset: terms.asset,
          network: terms.network,
          payTo: terms.payTo,
          resource: terms.resource,
          payer: ledger.address,
          payload,
        },
        null,
        2,
      ),
    );
    return;
  }

  const paid = await fetch(url, { headers: prepared.headers });
  const text = await paid.text();
  try {
    const settlement = await prepared.settle(paid);
    const protocolHeader = paid.headers.get('payment-response');
    const protocol = protocolHeader ? decodeX402Header<X402SettlementResponse>(protocolHeader) : undefined;
    console.log(
      JSON.stringify(
        {
          paid: true,
          status: paid.status,
          payer: ledger.address,
          amount: terms.amount,
          asset: terms.asset,
          settlement,
          protocol,
          body: text.slice(0, 1000),
        },
        null,
        2,
      ),
    );
  } catch (error) {
    console.error(
      JSON.stringify(
        {
          paid: false,
          status: paid.status,
          error: error instanceof Error ? error.message : String(error),
          body: text.slice(0, 500),
          payload: (() => {
            try {
              const decoded = decodeX402Header<X402PaymentRequiredV2>(paid.headers.get('payment-required') ?? '');
              return decoded.error;
            } catch {
              return undefined;
            }
          })(),
        },
        null,
        2,
      ),
    );
    process.exitCode = 1;
  }
}

async function main(): Promise<void> {
  const [command, ...args] = process.argv.slice(2);
  if (!command || command === 'help' || command === '--help' || command === '-h') {
    usage();
    return;
  }

  if (command === 'keygen') {
    const outDir = flagValue(args, '--out') ?? '.keys';
    mkdirSync(outDir, { recursive: true, mode: 0o700 });
    const { publicKey, privateKey } = generateKeyPair();
    const pubPath = join(outDir, 'issuer.pub.pem');
    const keyPath = join(outDir, 'issuer.key.pem');
    writeFileSync(pubPath, publicKey, { mode: 0o644 });
    writeFileSync(keyPath, privateKey, { mode: 0o600 });
    console.log(`public key: ${pubPath}`);
    console.log(`private key: ${keyPath} (keep secret, never commit)`);
    return;
  }

  if (command === 'verify') {
    const logPath = args[0];
    const pubPath = flagValue(args, '--pubkey');
    if (!logPath || !pubPath || logPath.startsWith('--')) {
      console.error('Usage: apg verify <receipts.jsonl> --pubkey <public-key.pem>');
      process.exitCode = 2;
      return;
    }
    const publicKey = readFileSync(pubPath, 'utf8');
    const lines = readFileSync(logPath, 'utf8')
      .split('\n')
      .map((line) => line.trim())
      .filter((line) => line.length > 0);
    const entries = lines.map((line) => JSON.parse(line) as ReceiptEntry);
    const result = verifyReceiptLog(entries, publicKey);
    if (result.ok) {
      console.log(`OK: ${entries.length} receipt(s) verified`);
    } else {
      console.error(`FAILED: ${result.errors.length} problem(s)`);
      for (const error of result.errors) console.error(`- ${error}`);
      process.exitCode = 1;
    }
    return;
  }

  if (command === 'wallet') {
    const sub = args[0];
    if (sub === 'new') {
      const rest = args.slice(1);
      const outDir = flagValue(rest, '--out') ?? '.keys';
      mkdirSync(outDir, { recursive: true, mode: 0o700 });
      const key = generatePrivateKey();
      const keyPath = join(outDir, 'payer.key');
      writeFileSync(keyPath, `${key}\n`, { mode: 0o600 });
      console.log(`address: ${addressFromPrivateKey(key)}`);
      console.log(`private key: ${keyPath} (keep secret, never commit; fund with test USDC)`);
      return;
    }
    if (sub === 'address') {
      const keyPath = flagValue(args.slice(1), '--key') ?? join('.keys', 'payer.key');
      console.log(addressFromPrivateKey(readPrivateKey(keyPath)));
      return;
    }
    console.error('Usage: apg wallet <new|address> [--out <dir>|--key <path>]');
    process.exitCode = 2;
    return;
  }

  if (command === 'x402') {
    const sub = args[0];
    if (sub === 'supported') {
      const rest = args.slice(1);
      const facilitator = new HttpFacilitator({
        baseUrl: flagValue(rest, '--facilitator') ?? DEFAULT_FACILITATOR,
      });
      const supported = await facilitator.supported();
      console.log(JSON.stringify(supported, null, 2));
      return;
    }
    if (sub === 'pay') {
      await runPay(args.slice(1));
      return;
    }
    console.error('Usage: apg x402 <supported|pay> ...');
    process.exitCode = 2;
    return;
  }

  console.error(`Unknown command: ${command}`);
  usage();
  process.exitCode = 2;
}

main().catch((error: unknown) => {
  console.error(error instanceof Error ? error.message : String(error));
  process.exitCode = 1;
});

