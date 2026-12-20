#!/usr/bin/env python3
"""Build the static storefront from catalog.json.

  build.py            # catalog.json -> site/
  build.py --open     # also print the index path

No dependencies. Every product gets a page; a missing preview becomes a
generated SVG placeholder so the store is never broken.
"""
import argparse
import html
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE / "site"

CSS = """
:root { color-scheme: dark; --bg:#07080f; --panel:#10121d; --line:#232637;
        --txt:#eaf1ff; --mut:#8ea6c8; --a:#22d3ee; --b:#a78bfa; --c:#f472b6; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--txt);
       font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
a { color:inherit; }
.wrap { max-width:1080px; margin:0 auto; padding:0 20px; }
header { padding:26px 0; border-bottom:1px solid var(--line); }
header .wrap { display:flex; align-items:center; justify-content:space-between; gap:16px; }
.brand { font-weight:800; letter-spacing:.14em; text-transform:uppercase;
         background:linear-gradient(90deg,var(--a),var(--b),var(--c));
         -webkit-background-clip:text; background-clip:text; color:transparent; }
nav a { color:var(--mut); text-decoration:none; margin-left:18px; font-size:14px; }
.hero { padding:64px 0 40px; }
.hero h1 { font-size:clamp(30px,5vw,52px); margin:0 0 10px; line-height:1.1; }
.hero p { color:var(--mut); max-width:620px; margin:0; }
.grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(260px,1fr));
        gap:20px; padding:20px 0 70px; }
.card { background:var(--panel); border:1px solid var(--line); border-radius:14px;
        overflow:hidden; text-decoration:none; display:flex; flex-direction:column;
        transition:transform .15s, border-color .15s; }
.card:hover { transform:translateY(-3px); border-color:#3a3f5c; }
.card .shot { aspect-ratio:4/3; background:#0b0d17; display:block; }
.card .shot img, .card .shot svg { width:100%; height:100%; object-fit:cover; display:block; }
.card .body { padding:14px 16px 16px; display:flex; justify-content:space-between; gap:10px; align-items:baseline; }
.card h3 { margin:0; font-size:16px; }
.price { color:var(--a); font-weight:700; white-space:nowrap; }
.chip { display:inline-block; font-size:11px; letter-spacing:.12em; text-transform:uppercase;
        color:var(--b); border:1px solid var(--line); border-radius:999px; padding:3px 10px; }
.product { display:grid; grid-template-columns:minmax(0,1.1fr) minmax(0,.9fr);
           gap:40px; padding:50px 0 80px; align-items:start; }
.product .shot { border-radius:16px; overflow:hidden; border:1px solid var(--line); background:var(--panel); }
.product .shot img, .product .shot svg { width:100%; display:block; }
.product h1 { font-size:clamp(26px,4vw,40px); margin:12px 0 8px; }
.product .desc { color:var(--mut); }
.product .price { font-size:30px; margin:18px 0; }
.btn { display:inline-block; background:linear-gradient(90deg,var(--a),var(--b));
       color:#04050d; font-weight:800; padding:13px 24px; border-radius:10px;
       text-decoration:none; }
.btn.off { background:var(--line); color:var(--mut); }
.meta { list-style:none; padding:0; margin:22px 0; border-top:1px solid var(--line); }
.meta li { display:flex; justify-content:space-between; gap:14px; padding:10px 0;
           border-bottom:1px solid var(--line); font-size:14px; }
.meta span:first-child { color:var(--mut); }
.tags { display:flex; gap:8px; flex-wrap:wrap; }
footer { border-top:1px solid var(--line); color:var(--mut); font-size:13px; padding:22px 0 40px; }
.back { color:var(--mut); text-decoration:none; font-size:14px; }
@media (max-width:760px) { .product { grid-template-columns:1fr; } }
"""


def esc(value):
    return html.escape(str(value if value is not None else ""))


def money(value):
    try:
        return f"${float(value):g}"
    except (TypeError, ValueError):
        return esc(value)


def placeholder(title):
    label = esc(title)[:28]
    return (
        '<svg viewBox="0 0 400 300" xmlns="http://www.w3.org/2000/svg" role="img">'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#22d3ee"/><stop offset=".55" stop-color="#a78bfa"/>'
        '<stop offset="1" stop-color="#f472b6"/></linearGradient></defs>'
        '<rect width="400" height="300" fill="#0b0d17"/>'
        '<g fill="none" stroke="url(#g)" stroke-width="3" opacity=".9">'
        '<path d="M200 70 300 125 300 205 200 260 100 205 100 125Z"/>'
        '<path d="M200 70 200 150M200 150 300 205M200 150 100 205"/></g>'
        f'<text x="200" y="288" fill="#8ea6c8" font-family="system-ui" font-size="13"'
        f' text-anchor="middle">{label}</text></svg>'
    )


def preview(product):
    src = (product.get("preview") or "").strip()
    if src:
        path = HERE / src
        if path.exists():
            target = SITE / "previews" / f"{product['slug']}{path.suffix.lower()}"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            return f'<img src="previews/{esc(target.name)}" alt="{esc(product.get("title"))}">'
    return placeholder(product.get("title") or "Preview coming")


def page(title, body, brand):
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        "<meta name=\"theme-color\" content=\"#07080f\">"
        f"<title>{esc(title)}</title><style>{CSS}</style></head><body>"
        "<header><div class=\"wrap\">"
        f"<a class=\"brand\" href=\"index.html\">{esc(brand)}</a>"
        "<nav><a href=\"index.html\">Store</a><a href=\"index.html#license\">License</a></nav>"
        "</div></header>"
        f"<main class=\"wrap\">{body}</main>"
        f"<footer><div class=\"wrap\">{esc(brand)} - original 3D files. "
        "Checkout and delivery are handled by the hosted store.</div></footer>"
        "</body></html>"
    )


def product_page(p):
    buy = (p.get("buy_url") or "").strip()
    button = (f'<a class="btn" href="{esc(buy)}" rel="noopener">Buy now</a>' if buy
              else '<span class="btn off">Checkout link coming soon</span>')
    formats = ", ".join(p.get("formats") or []) or "-"
    tags = "".join(f'<span class="chip">{esc(t)}</span>' for t in (p.get("tags") or []))
    body = (
        '<section class="product">'
        f'<div class="shot">{preview(p)}</div>'
        '<div>'
        '<a class="back" href="index.html">&larr; Back to the store</a>'
        f'<div class="chip">{esc(p.get("category") or "3d")}</div>'
        f'<h1>{esc(p.get("title"))}</h1>'
        f'<p class="desc">{esc(p.get("description"))}</p>'
        f'<div class="price">{money(p.get("price"))}</div>'
        f'{button}'
        '<ul class="meta">'
        f'<li><span>Formats</span><span>{esc(formats)}</span></li>'
        f'<li><span>License</span><span>{esc(p.get("license"))}</span></li>'
        f'<li><span>Delivery</span><span>Instant download</span></li>'
        '</ul>'
        f'<div class="tags">{tags}</div>'
        '</div></section>'
    )
    return page(p.get("title") or "Product", body, p.get("_brand") or "3D Store")


def index_page(catalog):
    brand = catalog.get("brand") or "3D Store"
    cards = []
    for p in catalog.get("products", []):
        cards.append(
            f'<a class="card" href="{esc(p["slug"])}.html">'
            f'<span class="shot">{preview(p)}</span>'
            f'<div class="body"><h3>{esc(p.get("title"))}</h3>'
            f'<span class="price">{money(p.get("price"))}</span></div></a>'
        )
    body = (
        f'<section class="hero"><h1>{esc(catalog.get("tagline") or "Original 3D files")}</h1>'
        f'<p>{esc(brand)} sells models for 3D printing, game development and Blender kits '
        '- made here, licensed clearly, delivered instantly.</p></section>'
        f'<section class="grid">{"".join(cards)}</section>'
        '<section id="license" style="padding:0 0 70px">'
        '<h2>Licensing</h2>'
        '<p style="color:var(--mut);max-width:640px">Every product ships with its license '
        'inside the download. Personal licenses cover printing and using the files; '
        'commercial licenses cover selling the printed result or using the model in a game. '
        'Reselling or redistributing the source files is never allowed.</p>'
        '</section>'
    )
    return page(brand, body, brand)


def main(argv=None):
    ap = argparse.ArgumentParser(description="catalog.json -> static storefront")
    ap.add_argument("--open", action="store_true", help="print the index path")
    args = ap.parse_args(argv)
    catalog = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))
    products = catalog.get("products", [])
    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir(parents=True)
    for p in products:
        p["_brand"] = catalog.get("brand") or "3D Store"
        (SITE / f"{p['slug']}.html").write_text(product_page(p), encoding="utf-8")
    (SITE / "index.html").write_text(index_page(catalog), encoding="utf-8")
    print(f"Store: {SITE / 'index.html'} ({len(products)} products)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
