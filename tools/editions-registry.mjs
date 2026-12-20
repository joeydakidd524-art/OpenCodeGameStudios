#!/usr/bin/env node
/* Card editions registry.
   Reads claim messages from the public ntfy registry topic and assigns serials
   (first claim wins), then writes data/editions.json which the AMGPICKZ app reads.
   Runs for free in GitHub Actions - see .github/workflows/editions.yml. */
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { pathToFileURL } from "node:url";

const TOPIC = process.env.AMGPICKZ_REGISTRY_TOPIC || "congo-card-registry-v1";
const NTFY_BASE = process.env.CONGO_NTFY_BASE || "https://ntfy.envs.net";
const OUT = process.env.AMGPICKZ_EDITIONS_FILE || "data/editions.json";
const SINCE = process.env.AMGPICKZ_REGISTRY_SINCE || "12h";
const MAX_CARDS = 5000;

export function hashCode(s){
  let h = 2166136261;
  const str = String(s || "");
  for (let i = 0; i < str.length; i++){ h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
/* Deterministic edition size - keep in sync with
   mobile/player-props-board/www/index.html (editionSizeFor).
   1/1 is reserved for the very top of the legendary tier. */
export const EDITION_CAPS = { common:[2500, 5000], rare:[500, 1000], epic:[100, 250] };
export function editionSizeFor(cid, rar){
  const roll = (hashCode(cid) % 1000) / 1000;
  if (rar === "legendary") return roll < 0.01 ? 1 : (roll < 0.30 ? 3 : 5);
  if (roll < 0.05) return 1;
  const caps = EDITION_CAPS[rar] || EDITION_CAPS.common;
  return roll < 0.35 ? caps[0] : caps[1];
}
export function parseClaims(lines){
  const out = [];
  for (const line of String(lines || "").split("\n")){
    if (!line.trim()) continue;
    let env; try{ env = JSON.parse(line); }catch(e){ continue; }
    if (!env || env.event !== "message" || !env.message) continue;
    let m; try{ m = JSON.parse(env.message); }catch(e){ continue; }
    if (!m || m.kind !== "cardclaim" || !m.cid) continue;
    out.push({
      mid: String(env.id || ""),
      time: Number(env.time) || 0,
      cid: String(m.cid).slice(0, 120),
      device: String(m.device || "").slice(0, 40),
      name: String(m.name || "Fan").slice(0, 24),
      rar: String(m.rar || "common").slice(0, 20),
      sty: m.sty ? String(m.sty).slice(0, 20) : null,
      label: String(m.label || "").slice(0, 80)
    });
  }
  return out;
}
export function parseTransfers(lines){
  const out = [];
  for (const line of String(lines || "").split("\n")){
    if (!line.trim()) continue;
    let env; try{ env = JSON.parse(line); }catch(e){ continue; }
    if (!env || env.event !== "message" || !env.message) continue;
    let m; try{ m = JSON.parse(env.message); }catch(e){ continue; }
    if (!m || m.kind !== "cardtransfer" || !m.tradeId) continue;
    out.push({
      tradeId: String(m.tradeId).slice(0, 40),
      receipt: String(m.receipt || "").slice(0, 40),
      fromDevice: String(m.fromDevice || "").slice(0, 40),
      toDevice: String(m.toDevice || "").slice(0, 40),
      cids: Array.isArray(m.cids) ? m.cids.slice(0, 6).map(x => String(x).slice(0, 80)) : [],
      time: Number(env.time) || 0
    });
  }
  return out;
}
export function assignTransfers(reg, transfers){
  reg.transfers = reg.transfers || {};
  let added = 0;
  for (const t of transfers){
    if (reg.transfers[t.tradeId]) continue;
    reg.transfers[t.tradeId] = { receipt: t.receipt, fromDevice: t.fromDevice, toDevice: t.toDevice, cids: t.cids, at: new Date((t.time || 0) * 1000 || Date.now()).toISOString() };
    added++;
  }
  const ids = Object.keys(reg.transfers);
  if (ids.length > 500){ ids.sort((a, b) => String(reg.transfers[a].at).localeCompare(String(reg.transfers[b].at))); ids.slice(0, ids.length - 500).forEach(id => delete reg.transfers[id]); }
  return added;
}
export function assignClaims(reg, claims){
  reg.cards = reg.cards || {};
  const known = new Set();
  for (const cid in reg.cards) for (const cl of (reg.cards[cid].claims || [])) if (cl.mid) known.add(cl.mid);
  const sorted = [...claims].sort((a, b) => (a.time - b.time) || (a.mid < b.mid ? -1 : a.mid > b.mid ? 1 : 0));
  let added = 0;
  for (const cl of sorted){
    if (!cl.mid || known.has(cl.mid)) continue;
    known.add(cl.mid);
    const edition = editionSizeFor(cl.cid, cl.rar);
    if (!edition) continue; // open edition - nothing to serialize
    const ent = reg.cards[cl.cid] = reg.cards[cl.cid] || { edition, claims: [] };
    if (ent.claims.length >= ent.edition){ ent.rejected = (ent.rejected || 0) + 1; continue; }
    ent.claims.push({ mid: cl.mid, serial: ent.claims.length + 1, device: cl.device, name: cl.name, rar: cl.rar, sty: cl.sty || null, label: cl.label || "", at: new Date().toISOString() });
    added++;
  }
  return added;
}
async function main(){
  const r = await fetch(`${NTFY_BASE}/${TOPIC}/json?poll=1&since=${SINCE}`);
  if (!r.ok) throw new Error("relay HTTP " + r.status);
  const raw = await r.text();
  const claims = parseClaims(raw);
  const transfers = parseTransfers(raw);
  let reg = { updated: null, cards: {} };
  if (existsSync(OUT)){ try{ reg = JSON.parse(readFileSync(OUT, "utf8")); }catch(e){} }
  const added = assignClaims(reg, claims);
  const addedTransfers = assignTransfers(reg, transfers);
  reg.updated = new Date().toISOString();
  reg.cards = Object.fromEntries(
    Object.entries(reg.cards)
      .sort((a, b) => ((b[1].claims || []).length) - ((a[1].claims || []).length))
      .slice(0, MAX_CARDS)
  );
  mkdirSync(dirname(OUT), { recursive: true });
  writeFileSync(OUT, JSON.stringify(reg, null, 1) + "\n");
  console.log(`claims seen: ${claims.length}, new: ${added}, cards: ${Object.keys(reg.cards).length}, transfers: ${addedTransfers}`);
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href){
  main().catch(e => { console.error(e && e.message || e); process.exit(1); });
}
