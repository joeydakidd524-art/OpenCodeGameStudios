# 3D Store starter kit

Sell 3D files from our own storefront: a static site (hostable on GitHub
Pages) generated from `catalog.json`, with checkout handled by a hosted
platform such as Payhip, Gumroad or Lemon Squeezy, so we never touch card
data or sales tax.

## The plan

### 1. Pick the first lanes (do not launch all four at once)

Four product lines means four different buyers. Start with one print line
and one game line, prove them, then add the rest:

| Line | Buyer | Typical price | Where the traffic comes from |
|---|---|---|---|
| 3D-print models (STL/3MF) | printer owners, tabletop players | $3-$15 each, $15-$40 bundles | print marketplaces, Facebook groups, Pinterest |
| Game-ready assets (GLB/FBX) | indie devs, game jams | $10-$60 | itch.io, marketplaces, dev communities |
| Blender source scenes / kits | hobbyists, creators | $15-$80 | YouTube/tutorials, Gumroad discover |
| AI-generated models | curiosity buyers | $2-$20 | social, bundles |

### 2. Make three seed products before building anything prettier

An empty store sells nothing. The first goal is 3 finished products in one
lane, each with: model file(s), 3-5 preview renders, a written description,
and a license. Use `products/sample-cube/` as the folder template.

An AI-generated mesh becomes a product with:

```bash
python3 intake.py ~/storage/downloads/dragon.glb --title "Crystal Dragon" \
    --price 9 --preview ~/storage/downloads/dragon-render.jpg --tags dragon,fantasy
```

That creates `products/<slug>/`, writes `meta.json`, and adds the product to
`catalog.json`. Before selling AI output, check the generator's commercial
terms: free tiers often carry CC BY or non-commercial limits, paid plans
usually grant private commercial use.

### 3. Package every product the same way

`package.py` validates a product folder and builds the delivery zip:

```bash
python3 package.py products/sample-cube
```

It checks the model formats, the previews, the metadata and the license,
then writes `dist/<slug>.zip` plus `dist/<slug>-listing.md` (the text you
paste into the checkout platform).

Allowed model files: STL, 3MF, OBJ, GLB, GLTF, FBX, BLEND, USDZ.

### 4. Build the storefront

```bash
python3 build.py            # catalog.json -> site/
```

`site/index.html` is the store grid, `site/<slug>.html` each product page.
Open `site/index.html` locally or push it to GitHub Pages. Every product's
Buy button points at its `buy_url` - the hosted checkout product page.

### 5. Checkout (recommended: Payhip)

| Platform | Fee | Sales tax | Notes |
|---|---|---|---|
| Payhip | 5% + processing | handles EU/UK VAT | cheapest hosted merchant of record; Pro plans drop the 5% |
| Gumroad | 10% + $0.50 + processing | merchant of record | simplest, but the most expensive per sale |
| Lemon Squeezy | 5% + $0.50 | merchant of record | good for software licenses |
| Shopify | monthly fee + app | you handle it | full store, most work |

Start on the free plan, put each product's checkout URL in `catalog.json`
as `buy_url`, and let the platform deliver the zip and the receipt.

### 6. License model

Two licenses, sold as separate tiers (commercial at roughly 3-5x the
personal price):

- `licenses/PERSONAL-USE.md` - print/use, no resale, no redistribution.
- `licenses/COMMERCIAL-USE.md` - sell printed or in-game results, no
  reselling the source files.

Both files ship inside every zip. Include the license in the product
description too - buyers ask.

### 7. Launch checklist

- [ ] 3 products packaged and listed in `catalog.json`
- [ ] checkout account created and `buy_url` filled per product
- [ ] storefront on GitHub Pages (or any static host)
- [ ] one Facebook/Instagram post per product with a preview image
- [ ] license inside each zip and on each product page
- [ ] first bundle planned (3 files for ~2x the single price)

## Files

```text
apps/3d-store/
├── catalog.json          # every product: metadata + buy URL
├── intake.py             # AI model + preview -> product folder + catalog entry
├── build.py              # catalog.json -> static storefront
├── package.py            # validate a product folder -> delivery zip
├── licenses/             # personal + commercial license text
├── products/             # one folder per product (meta.json + files)
└── site/                 # generated storefront (gitignored)
```

## Pricing notes (2026)

- Print marketplaces: Cults3D keeps ~20%, MyMiniFactory 10-15%, CGTrader
  30-35% - your own store keeps 90-95% after the checkout fee.
- Bundle aggressively: a 3-file bundle at 2x the single price outsells
  singles for most print creators.
- Price in whole dollars, include a free teaser model, and always show a
  clean preview - the preview is the product for a file download.
