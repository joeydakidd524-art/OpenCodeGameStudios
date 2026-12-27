#!/usr/bin/env node
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { generateKeyPair } from './token.ts';
import { verifyReceiptLog, type ReceiptEntry } from './receipt.ts';

function usage(): void {
  console.log(`apg — AgentPay Guard CLI

Usage:
  apg keygen [--out <dir>]              Generate an Ed25519 issuer key pair (default .keys)
  apg verify <receipts.jsonl> --pubkey <public-key.pem>
                                        Verify a receipt log offline
  apg help                              Show this help
`);
}

function flagValue(args: string[], flag: string): string | undefined {
  const index = args.indexOf(flag);
  if (index === -1) return undefined;
  return args[index + 1];
}

function main(): void {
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

  console.error(`Unknown command: ${command}`);
  usage();
  process.exitCode = 2;
}

main();
