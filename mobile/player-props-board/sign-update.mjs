#!/usr/bin/env node
// Signs updates.json for AMGPICKZ's in-app auto-updater.
//
// The bundled app only accepts a remote payload when BOTH checks pass:
//   1. sha256(html) === updates.json.sha256
//   2. ECDSA-P256 signature over "<build>\n<url>\n<sha256>" verifies against
//      the public key embedded in www/index.html (bootstrapper/updater).
// Anyone able to write the GitHub repo still cannot forge an update without
// this private key. NEVER commit the private key. Default location:
//   ~/.congo-update-signing.pem   (override with AMGPICKZ_SIGN_KEY env var)
// Workflow for each release: bump APP_BUILD in www/index.html FIRST, update
// updates.json build/notes, THEN run:  node sign-update.mjs
// Do not edit www/index.html after signing without re-running this script.
import crypto from "crypto";
import fs from "fs";
import os from "os";
import path from "path";
import { fileURLToPath } from "url";

const root = path.dirname(fileURLToPath(import.meta.url));
const keyPath = process.env.AMGPICKZ_SIGN_KEY || path.join(os.homedir(), ".congo-update-signing.pem");
if (!fs.existsSync(keyPath)) {
  console.error("Signing key not found at " + keyPath + " (set AMGPICKZ_SIGN_KEY). Refusing to write an unsigned manifest.");
  process.exit(1);
}
const html = fs.readFileSync(path.join(root, "www", "index.html"));
const sha256 = crypto.createHash("sha256").update(html).digest("hex");
const manifestPath = path.join(root, "updates.json");
const m = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
if (!m.build || !m.url) {
  console.error("updates.json needs build + url before signing.");
  process.exit(1);
}
const data = Buffer.from(`${m.build}\n${m.url}\n${sha256}`);
const sig = crypto.sign("sha256", data, { key: fs.readFileSync(keyPath, "utf8"), dsaEncoding: "ieee-p1363" });
m.sha256 = sha256;
m.sig = sig.toString("base64");
fs.writeFileSync(manifestPath, JSON.stringify(m, null, 2) + "\n");
const pub = crypto.createPublicKey(fs.readFileSync(keyPath, "utf8"));
const ok = crypto.verify("sha256", data, { key: pub, dsaEncoding: "ieee-p1363" }, sig);
console.log(`Signed build ${m.build} sha256=${sha256.slice(0, 12)}... verify=${ok}`);
if (!ok) process.exit(1);
