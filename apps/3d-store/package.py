#!/usr/bin/env python3
"""Validate a product folder and build its delivery zip.

  package.py products/sample-cube

A product folder holds a meta.json, the model file(s) and at least one
preview image:

  products/<slug>/
  ├── meta.json       # slug, title, price, category, description, license, ...
  ├── model.stl       # any of STL 3MF OBJ GLB GLTF FBX BLEND USDZ
  ├── preview.jpg     # at least one JPG/PNG/WEBP
  └── (anything else) # readme, print settings, extra renders

Output: dist/<slug>.zip (files + LICENSE.md) and dist/<slug>-listing.md
(the text to paste into the checkout platform).
"""
import argparse
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIST = HERE / "dist"
MODEL_EXT = {".stl", ".3mf", ".obj", ".glb", ".gltf", ".fbx", ".blend", ".usdz"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
REQUIRED = ("slug", "title", "price", "category", "description", "license")
LICENSES = {"personal": "PERSONAL-USE.md", "commercial": "COMMERCIAL-USE.md"}


def load_meta(folder):
    path = folder / "meta.json"
    if not path.exists():
        return None, ["meta.json is missing"]
    try:
        return json.loads(path.read_text(encoding="utf-8")), []
    except Exception as e:
        return None, ["meta.json is not valid JSON: " + str(e)]


def check(folder):
    meta, errors = load_meta(folder)
    if meta is None:
        return None, errors, [], []
    for key in REQUIRED:
        if not meta.get(key):
            errors.append("meta.json is missing '" + key + "'")
    if meta.get("license") not in LICENSES:
        errors.append("license must be one of: " + ", ".join(LICENSES))
    files = [f for f in folder.rglob("*") if f.is_file() and f.name != "meta.json"]
    models = [f for f in files if f.suffix.lower() in MODEL_EXT]
    previews = [f for f in files if f.suffix.lower() in IMAGE_EXT]
    if not models:
        errors.append("no model file (allowed: " + " ".join(sorted(e[1:].upper() for e in MODEL_EXT)) + ")")
    if not previews:
        errors.append("no preview image (JPG/PNG/WEBP) - buyers need to see it")
    for f in files:
        if f.suffix.lower() not in MODEL_EXT | IMAGE_EXT and f.name.lower() not in ("readme.md", "readme.txt", "print-settings.txt"):
            errors.append("unexpected file in the package: " + str(f.relative_to(folder)))
    return meta, errors, models, previews


def listing(meta, models):
    price = f"${float(meta['price']):g}" if isinstance(meta.get("price"), (int, float)) else "$" + str(meta.get("price"))
    lines = [
        "# " + str(meta["title"]),
        "",
        "- Price: " + price,
        "- Category: " + str(meta["category"]),
        "- Formats: " + ", ".join(sorted({m.suffix[1:].upper() for m in models})),
        "- License: " + str(meta["license"]),
        "- Tags: " + ", ".join(meta.get("tags") or []),
        "",
        str(meta["description"]),
        "",
        "Instant download. The zip includes the model files, preview renders and the license.",
    ]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="validate a product folder and zip it")
    ap.add_argument("folder", help="product folder, e.g. products/sample-cube")
    ap.add_argument("--no-zip", action="store_true", help="validate only")
    args = ap.parse_args(argv)
    folder = (HERE / args.folder).resolve() if not Path(args.folder).is_absolute() else Path(args.folder)
    if not folder.is_dir():
        sys.exit("not a folder: " + str(folder))
    meta, errors, models, previews = check(folder)
    if errors:
        print("NOT READY:")
        for e in errors:
            print("  - " + e)
        return 1
    print(f"OK {meta['slug']}: {meta['title']} (${meta['price']})")
    print(f"   models: {', '.join(m.name for m in models)}")
    print(f"   previews: {len(previews)}")
    print(f"   license: {meta['license']}")
    if args.no_zip:
        return 0
    DIST.mkdir(parents=True, exist_ok=True)
    zip_path = DIST / (str(meta["slug"]) + ".zip")
    license_src = HERE / "licenses" / LICENSES[meta["license"]]
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file() and f.name != "meta.json":
                z.write(f, f.relative_to(folder))
        z.write(license_src, "LICENSE.md")
    listing_path = DIST / (str(meta["slug"]) + "-listing.md")
    listing_path.write_text(listing(meta, models), encoding="utf-8")
    print("   zip: " + str(zip_path))
    print("   listing: " + str(listing_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
