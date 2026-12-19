#!/usr/bin/env node
'use strict';
/**
 * Syntax check for every inline script in www/index.html - no temp files.
 *
 *   node mobile/player-props-board/tests/check-syntax.mjs
 */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import vm from 'node:vm';

const here = path.dirname(fileURLToPath(import.meta.url));
const file = path.join(here, '..', 'www', 'index.html');
const html = readFileSync(file, 'utf8');
const scripts = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]);

let failed = 0;
scripts.forEach((code, i) => {
  try {
    new vm.Script(code, { filename: `index.html script #${i + 1}` });
  } catch (e) {
    failed++;
    console.error(`FAIL script #${i + 1}: ${e.message}`);
  }
});
console.log(failed ? `${failed} script(s) failed` : `all ${scripts.length} inline scripts parse`);
process.exit(failed ? 1 : 0);
