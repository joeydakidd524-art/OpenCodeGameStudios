#!/usr/bin/env node
/**
 * 3D Store x402 paid endpoint.
 *
 * Serves the public catalog and previews and protects product downloads with
 * AgentPay Guard's `createX402ResourceHandler`. The storefront keeps its
 * existing hosted-checkout flow; this server is the agent-payable surface.
 *
 *   node apps/3d-store/server.ts --pay-to 0x... [--facilitator <url>|mock]
 *     [--network eip155:84532] [--price-atomic <n>] [--port 4021] [--open]
 *
 * With `--facilitator https://x402.org/facilitator` (default for paid mode)
 * the paid route is Base Sepolia USDC via EIP-3009. `--facilitator mock`
 * exercises the full protocol offline with no funds.
 */
import { createServer, type IncomingMessage, type Server, type ServerResponse } from 'node:http';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, extname, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  HttpFacilitator,
  MockFacilitator,
  createX402ResourceHandler,
  isAddress,
  type X402Facilitator,
  type X402PaymentRequiredV2,
  type X402PaymentRequirementV2,
} from '../../packages/agentpay-guard/src/index.ts';

const HERE = dirname(fileURLToPath(import.meta.url));

export const BASE_SEPOLIA_USDC = '0x036CbD53842c5426634e7929541eC2318f3dCF7e';
export const DEFAULT_NETWORK = 'eip155:84532';
export const USDC_DECIMALS = 6;
const SLUG_RE = /^[a-z0-9][a-z0-9-]*$/;

export interface StoreProduct {
  slug: string;
  title: string;
  price: number;
  category?: string;
  description?: string;
  formats?: string[];
  tags?: string[];
  license?: string;
  preview?: string;
  buy_url?: string;
  [key: string]: unknown;
}

export interface StoreCatalog {
  brand?: string;
  tagline?: string;
  url?: string;
  products: StoreProduct[];
  [key: string]: unknown;
}

export interface StoreServerOptions {
  /** Store directory containing catalog.json and dist/. Defaults to this app. */
  root?: string;
  /** Receiving address (the x402 `payTo`). Required unless `open` is true. */
  payTo?: string;
  /** CAIP-2 network, defaults to Base Sepolia (`eip155:84532`). */
  network?: string;
  /** Payment asset address, defaults to Base Sepolia USDC. */
  asset?: string;
  /** EIP-712 token name/version in `requirement.extra`. */
  assetName?: string;
  assetVersion?: string;
  /** X402Facilitator used to verify and settle payments. */
  facilitator: X402Facilitator;
  /** Override every product's atomic price (e.g. `5000` for demos). */
  priceAtomic?: string;
  /** Serve downloads without payment (local browsing only). */
  open?: boolean;
  maxTimeoutSeconds?: number;
  corsOrigin?: string;
}

export function loadCatalog(root: string = HERE): StoreCatalog {
  const raw = JSON.parse(readFileSync(join(root, 'catalog.json'), 'utf8')) as unknown;
  if (!raw || typeof raw !== 'object' || !Array.isArray((raw as StoreCatalog).products)) {
    throw new Error('catalog.json must contain a products array');
  }
  const catalog = raw as StoreCatalog;
  for (const product of catalog.products) {
    if (!product || typeof product.slug !== 'string' || !SLUG_RE.test(product.slug)) {
      throw new Error(`catalog.json has an invalid product slug: ${JSON.stringify(product?.slug)}`);
    }
    if (typeof product.title !== 'string' || product.title.length === 0) {
      throw new Error(`catalog product ${product.slug} is missing a title`);
    }
  }
  return catalog;
}

/** Convert a catalog USD price to 6-decimal USDC atomic units. */
export function priceToAtomic(price: number, decimals: number = USDC_DECIMALS): string {
  if (typeof price !== 'number' || !Number.isFinite(price) || price <= 0) {
    throw new Error(`Invalid product price: ${String(price)}`);
  }
  const scaled = Math.round(price * 10 ** decimals);
  if (!Number.isSafeInteger(scaled) || scaled <= 0) {
    throw new Error(`Product price cannot be represented in atomic units: ${String(price)}`);
  }
  return BigInt(scaled).toString();
}

function atomicPriceFor(product: StoreProduct, override?: string): string {
  if (override !== undefined) return override;
  return priceToAtomic(product.price);
}

function sendJson(
  res: ServerResponse,
  status: number,
  payload: unknown,
  headers: Record<string, string> = {},
): void {
  const body = Buffer.from(JSON.stringify(payload), 'utf8');
  res.writeHead(status, {
    'content-type': 'application/json',
    'content-length': String(body.length),
    ...headers,
  });
  res.end(body);
}

function downloadSlug(pathname: string): string | null {
  const match = /^\/download\/([a-z0-9][a-z0-9-]*)\.zip$/.exec(pathname);
  return match ? match[1] : null;
}

function previewSlug(pathname: string): string | null {
  const match = /^\/preview\/([a-z0-9][a-z0-9-]*)$/.exec(pathname);
  return match ? match[1] : null;
}

function contentTypeFor(file: string): string {
  switch (extname(file).toLowerCase()) {
    case '.jpg':
    case '.jpeg':
      return 'image/jpeg';
    case '.png':
      return 'image/png';
    case '.webp':
      return 'image/webp';
    default:
      return 'application/octet-stream';
  }
}

function resolveInside(root: string, candidate: string): string | null {
  const rootPath = resolve(root);
  const full = resolve(rootPath, candidate);
  if (full !== rootPath && !full.startsWith(rootPath + sep)) return null;
  return full;
}

function zipResponse(root: string, slug: string): Response {
  const zipPath = join(root, 'dist', `${slug}.zip`);
  const bytes = readFileSync(zipPath);
  return new Response(bytes, {
    status: 200,
    headers: {
      'content-type': 'application/zip',
      'content-disposition': `attachment; filename="${slug}.zip"`,
      'cache-control': 'no-store',
      'x-3d-store-product': slug,
    },
  });
}

export function createStoreServer(options: StoreServerOptions): Server {
  const root = resolve(options.root ?? HERE);
  const catalog = loadCatalog(root);
  const open = options.open ?? false;
  const network = options.network ?? DEFAULT_NETWORK;
  const asset = options.asset ?? BASE_SEPOLIA_USDC;
  const assetName = options.assetName ?? 'USDC';
  const assetVersion = options.assetVersion ?? '2';
  const maxTimeoutSeconds = options.maxTimeoutSeconds ?? 60;

  if (!open) {
    if (!options.payTo || !isAddress(options.payTo)) {
      throw new Error('A valid EVM --pay-to address is required for x402 mode');
    }
    if (!isAddress(asset)) throw new Error(`Invalid asset address: ${asset}`);
  }
  if (options.priceAtomic !== undefined && !/^[0-9]+$/.test(options.priceAtomic)) {
    throw new Error('priceAtomic must be a positive decimal integer string');
  }
  if (options.priceAtomic !== undefined && BigInt(options.priceAtomic) <= 0n) {
    throw new Error('priceAtomic must be greater than zero');
  }

  const productBySlug = new Map(catalog.products.map((product) => [product.slug, product]));

  const requirementFor = (product: StoreProduct): X402PaymentRequirementV2 => ({
    scheme: 'exact',
    network,
    amount: atomicPriceFor(product, options.priceAtomic),
    asset,
    payTo: options.payTo as string,
    maxTimeoutSeconds,
    extra: { name: assetName, version: assetVersion },
  });

  const buildChallenge = (req: IncomingMessage): X402PaymentRequiredV2 => {
    const pathname = new URL(req.url ?? '/', 'http://localhost').pathname;
    const slug = downloadSlug(pathname);
    const product = slug ? productBySlug.get(slug) : undefined;
    const host = req.headers.host ?? '127.0.0.1';
    return {
      x402Version: 2,
      error: 'payment_required',
      resource: {
        url: `http://${host}${pathname}`,
        ...(product ? { description: product.title } : {}),
        mimeType: 'application/zip',
      },
      accepts: product ? [requirementFor(product)] : [],
    };
  };

  const paidDownload =
    open
      ? null
      : createX402ResourceHandler({
          challenge: buildChallenge,
          facilitator: options.facilitator,
          handler: (req) => {
            const pathname = new URL(req.url ?? '/', 'http://localhost').pathname;
            const slug = downloadSlug(pathname);
            if (!slug || !productBySlug.has(slug)) {
              return new Response(JSON.stringify({ error: 'not_found' }), {
                status: 404,
                headers: { 'content-type': 'application/json' },
              });
            }
            return zipResponse(root, slug);
          },
          ...(options.corsOrigin ? { corsOrigin: options.corsOrigin } : {}),
        });

  return createServer((req, res) => {
    const method = (req.method ?? 'GET').toUpperCase();
    if (method !== 'GET' && method !== 'HEAD' && method !== 'OPTIONS') {
      sendJson(res, 405, { error: 'method_not_allowed' });
      return;
    }
    const pathname = new URL(req.url ?? '/', 'http://localhost').pathname;

    if (pathname === '/health') {
      sendJson(res, 200, { ok: true, name: '3d-store', paid: !open });
      return;
    }

    if (pathname === '/catalog.json') {
      sendJson(res, 200, {
        ...catalog,
        products: catalog.products.map((product) => ({
          ...product,
          price_atomic: atomicPriceFor(product, options.priceAtomic),
          download_url: `/download/${product.slug}.zip`,
          paid: !open,
        })),
      });
      return;
    }

    const preview = previewSlug(pathname);
    if (preview) {
      const product = productBySlug.get(preview);
      const previewPath = product?.preview ? resolveInside(root, product.preview) : null;
      if (!previewPath || !existsSync(previewPath)) {
        sendJson(res, 404, { error: 'preview_not_found' });
        return;
      }
      const bytes = readFileSync(previewPath);
      res.writeHead(200, {
        'content-type': contentTypeFor(previewPath),
        'content-length': String(bytes.length),
        'cache-control': 'public, max-age=300',
      });
      res.end(method === 'HEAD' ? undefined : bytes);
      return;
    }

    const slug = downloadSlug(pathname);
    if (slug) {
      const product = productBySlug.get(slug);
      const zipPath = join(root, 'dist', `${slug}.zip`);
      if (!product || !existsSync(zipPath)) {
        sendJson(res, 404, { error: 'product_not_found', slug });
        return;
      }
      if (open || !paidDownload) {
        const bytes = readFileSync(zipPath);
        res.writeHead(200, {
          'content-type': 'application/zip',
          'content-length': String(bytes.length),
          'content-disposition': `attachment; filename="${slug}.zip"`,
          'cache-control': 'no-store',
          'x-3d-store-product': slug,
        });
        res.end(method === 'HEAD' ? undefined : bytes);
        return;
      }
      void paidDownload(req, res);
      return;
    }

    sendJson(res, 404, {
      error: 'not_found',
      hint: 'Try /catalog.json, /health, /preview/<slug>, or /download/<slug>.zip',
    });
  });
}

function argValue(args: string[], flag: string): string | undefined {
  const index = args.indexOf(flag);
  if (index === -1) return undefined;
  return args[index + 1];
}

function hasFlag(args: string[], flag: string): boolean {
  return args.includes(flag);
}

function usage(): void {
  console.log(`3D Store x402 server

Usage:
  node apps/3d-store/server.ts --pay-to <evm-address> [options]

Options:
  --pay-to <address>         Receiving EVM address (required for paid mode)
  --network <caip2>          Default eip155:84532 (Base Sepolia)
  --asset <address>          Default Base Sepolia USDC
  --asset-name <name>        Default USDC
  --asset-version <version>  Default 2
  --facilitator <url|mock>   Default https://x402.org/facilitator; use "mock" offline
  --price-atomic <n>         Override all product prices in atomic units
  --max-timeout <seconds>    Authorization lifetime, default 60
  --cors-origin <origin>     Add CORS headers for browser agents
  --host <host>              Default 127.0.0.1
  --port <port>              Default 4021
  --open                     Serve downloads without payment (local browsing)
`);
}

function isMain(): boolean {
  const entry = process.argv[1];
  if (!entry) return false;
  return resolve(entry) === fileURLToPath(import.meta.url);
}

if (isMain()) {
  const args = process.argv.slice(2);
  if (hasFlag(args, '--help') || hasFlag(args, '-h')) {
    usage();
  } else {
    const open = hasFlag(args, '--open');
    const network = argValue(args, '--network') ?? DEFAULT_NETWORK;
    const facilitatorSpec = argValue(args, '--facilitator') ?? (open ? 'mock' : 'https://x402.org/facilitator');
    const facilitator: X402Facilitator =
      facilitatorSpec === 'mock'
        ? new MockFacilitator({ network })
        : new HttpFacilitator({ baseUrl: facilitatorSpec });
    const server = createStoreServer({
      payTo: argValue(args, '--pay-to'),
      network,
      asset: argValue(args, '--asset'),
      assetName: argValue(args, '--asset-name'),
      assetVersion: argValue(args, '--asset-version'),
      priceAtomic: argValue(args, '--price-atomic'),
      maxTimeoutSeconds: argValue(args, '--max-timeout')
        ? Number(argValue(args, '--max-timeout'))
        : undefined,
      corsOrigin: argValue(args, '--cors-origin'),
      facilitator,
      open,
    });
    const host = argValue(args, '--host') ?? '127.0.0.1';
    const port = Number(argValue(args, '--port') ?? '4021');
    server.listen(port, host, () => {
      console.log(
        JSON.stringify(
          {
            listening: `http://${host}:${port}`,
            mode: open ? 'open' : 'x402',
            network,
            price_atomic: argValue(args, '--price-atomic') ?? 'from catalog.json',
            facilitator: facilitatorSpec === 'mock' ? 'mock' : facilitatorSpec,
          },
          null,
          2,
        ),
      );
      if (facilitatorSpec === 'mock' && !open) {
        console.error('NOTE: mock facilitator in use — no real funds move.');
      }
    });
    const shutdown = () => {
      server.close(() => process.exit(0));
    };
    process.on('SIGINT', shutdown);
    process.on('SIGTERM', shutdown);
  }
}

export { HERE as STORE_ROOT };
