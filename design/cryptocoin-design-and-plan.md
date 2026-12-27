# Cryptocoin Design & Plan (Utility / Payment Token)

Status: Draft for decision
Date: 2026-12-27

## 1. Goal

Create our own cryptocoin as a **payment / utility token** that can be used
within our apps and services (tips, purchases, membership, rewards), with a
low-cost launch path that can be developed and operated from this device.

This document is a technical plan, not financial or legal advice.

## 2. What kind of coin fits best

| Route | Description | Cost to launch | Effort | Verdict |
|-------|-------------|----------------|--------|---------|
| Off-chain ledger | Coin balances kept in our own database (points-style), no chain yet | $0 | Low | Good Stage 0, not a real coin |
| Token on existing chain | ERC-20 (Base, BSC, Polygon) or SPL token (Solana) deployed from a standard contract | Gas only (typically a few cents to a few dollars on L2/low-fee chains) | Medium | **Recommended** |
| Standalone Layer-1 blockchain | Own nodes, validators, consensus, explorers | High (thousands+/year in infra) | Very high | Not recommended; unrealistic from a phone |

**Recommendation:** build an **ERC-20 utility token on Base** (Ethereum L2,
low fees, Coinbase/MetaMask wallet support, OpenZeppelin standard contracts),
with an off-chain ledger abstraction in our app first so nothing blocks app
development. If ultra-low fees and fast transfers matter more than EVM
tooling, **Solana SPL** is the alternative to evaluate before finalizing.

Why not a standalone chain: a payment/utility token does not need its own
consensus network; existing chains give wallets, explorers, indexers and
security for free.

## 3. Token design (to be finalized)

| Field | Proposed default | Notes |
|-------|------------------|-------|
| Name / ticker | TBD | e.g. `OurCoin (OUR)` — must be unique on the chain |
| Standard | ERC-20 (Base) | Optional `ERC20Permit` for gasless approvals |
| Total supply | Fixed, e.g. 100,000,000 | Fixed supply avoids arbitrary minting risk |
| Decimals | 18 | Standard for ERC-20 |
| Minting | None after deployment (or owner-only with timelock) | Fixed supply is simpler and safer |
| Allocation | Treasury 60%, liquidity 20%, community/rewards 15%, team 5% | Decide real numbers before deploy |
| Utility | App payments, tips, membership discounts, rewards | Must have a real use, not just speculation |
| Backing | None by default | Do not promise redemption or profit; avoid securities/money-transmission risk |
| Treasury control | Multisig or hardware wallet | Never a single hot phone key in production |

### Decisions needed before development
1. Token name and ticker.
2. Chain: Base (recommended) vs Solana vs BSC/Polygon.
3. Fixed supply and allocation split.
4. Concrete utility: what can users pay for / unlock with it?
5. Who controls the treasury and how (multisig, timelock).
6. Legal check for our jurisdiction: payments, money transmission, securities,
   taxes, KYC/AML if exchanging for fiat.

## 4. Architecture

```
[App / Website]                         [Chain: Base]
  wallet connect (Coinbase/MetaMask)      ERC-20 contract (OpenZeppelin)
        |                                       ^
        v                                       |
  [Backend API] -- signed tx / indexer ------->+
    - price / conversion (USDC -> token)
    - order + payment records
    - webhooks / receipt verification
    - internal ledger (off-chain balances)
```

- **Contract:** standard OpenZeppelin ERC-20, verified source on the explorer,
  no custom transfer logic unless needed.
- **Payments:** customer pays in token (or pays USDC and backend swaps/credits);
  backend verifies on-chain receipt before fulfilling an order.
- **Off-chain ledger:** app balances are tracked internally and settled to
  chain when needed; keeps UX fast and avoids gas per action.
- **Wallets / keys:** user keys stay in their wallet; our treasury uses a
  multisig. Phone hot keys only for testnet.
- **Security:** no private keys in the repo or app; env/secret storage only;
  contract ownership renounced or moved to multisig/timelock; testnet first.

## 5. Phased plan

### Phase 0 — Decisions (this doc)
- Finalize name, chain, supply, allocation, utility, treasury policy.
- Output: updated design doc + ADR in `docs/architecture/`.

### Phase 1 — Local prototype (no real money)
- Write the token contract (OpenZeppelin ERC-20) and a small Node/ethers
  deployment + test script.
- Test supply, transfers, allowances, and owner behavior locally.
- Output: contract, tests, deploy script.

### Phase 2 — Testnet
- Deploy to Base Sepolia (or Solana devnet) from this device.
- Verify contract on the test explorer, transfer between wallets, test
  payment verification flow in the backend.
- Output: testnet contract address, demo flow, screenshots/tx hashes.

### Phase 3 — App integration (off-chain first)
- Add internal coin ledger and payment/utility logic to the target app.
- Wire wallet connect and "pay with coin" flow.
- Output: working feature behind a flag.

### Phase 4 — Security & compliance review
- Contract review (self-audit checklist + optional paid audit if value grows).
- Treasury multisig setup, key backup, incident/recovery plan.
- Legal review of payment/utility model.
- Output: security checklist, treasury setup, go/no-go gate.

### Phase 5 — Mainnet launch (small, staged)
- Deploy to Base mainnet; verify source; lock/renounce ownership as planned.
- Add a small liquidity pool only if trading is intended, or keep it
  app-only payment first.
- Output: mainnet address, launch record, user guide.

### Phase 6 — Operate
- Monitor transactions and backend payment verification.
- Keep an explorer link and support process for failed/incorrect payments.
- Revisit utility and tokenomics with real usage.

## 6. Costs and risks

- **Deployment:** gas only on Base/L2/low-fee chains; keep a small wallet
  balance for gas. (Check current fees at deploy time.)
- **Liquidity:** only needed if users must buy/sell on an exchange; can be
  significant and is the main financial risk.
- **Security:** contract bugs, lost keys, phishing, fake tokens with same name.
- **Regulatory:** payment tokens can trigger money-transmission, securities,
  tax, or consumer-protection rules depending on jurisdiction and how it is
  sold/promoted. Get professional advice before mainnet and never promise
  profit or redemption unless legally cleared.
- **Scope:** keep v1 minimal — a standard token + internal ledger + payment
  verification beats a custom chain.

## 7. Immediate next steps

1. Answer the six decisions in section 3.
2. Scaffold `.sol` contract + tests (or SPL script) once chain is chosen.
3. Deploy to testnet and run a real transfer test.
