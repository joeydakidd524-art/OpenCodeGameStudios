#!/usr/bin/env python3
"""Take an AI-generated model and turn it into a product folder.

  intake.py ~/storage/downloads/dragon.glb --title "Crystal Dragon" --price 9 \
      --category 3d-print --preview ~/storage/downloads/dragon-render.jpg \
      --license personal --tags dragon,fantasy

It creates products/<slug>/ (model + preview + meta.json), adds the product
to catalog.json, and prints the next steps (edit the description, package,
build, list on the checkout platform).

AI services give you the mesh; this gives it a SKU. Before selling anything,
check the generator's commercial terms - free tiers often carry CC BY or
non-commercial limits, paid plans usually grant private commercial use.
"""
import argparse
import json
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRODUCTS = HERE / "products"
CATALOG = HERE / "catalog.json"
MODEL_EXT = {".stl", ".3mf", ".obj", ".glb", ".gltf", ".fbx", ".blend", ".usdz"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def slugify(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "product"


def main(argv=None):
    ap = argparse.ArgumentParser(description="AI model -> product folder + catalog entry")
    ap.add_argument("model", help="the generated model file (GLB, STL, OBJ ...)")
    ap.add_argument("--title", required=True)
    ap.add_argument("--price", type=float, required=True)
    ap.add_argument("--category", default="3d-print",
                    choices=["3d-print", "game-asset", "blender-kit", "ai-model"])
    ap.add_argument("--description", default="")
    ap.add_argument("--preview", default="", help="render/screenshot of the model")
    ap.add_argument("--license", default="personal", choices=["personal", "commercial"])
    ap.add_argument("--tags", default="")
    ap.add_argument("--slug", default="")
    args = ap.parse_args(argv)

    model = Path(args.model).expanduser()
    if not model.exists():
        raise SystemExit("no such model file: " + str(model))
    if model.suffix.lower() not in MODEL_EXT:
        raise SystemExit("unsupported model format " + model.suffix + " (use " +
                         " ".join(sorted(e[1:].upper() for e in MODEL_EXT)) + ")")
    if args.preview:
        preview = Path(args.preview).expanduser()
        if not preview.exists():
            raise SystemExit("no such preview file: " + str(preview))
        if preview.suffix.lower() not in IMAGE_EXT:
            raise SystemExit("preview must be an image (JPG/PNG/WEBP)")

    slug = args.slug or slugify(args.title)
    folder = PRODUCTS / slug
    if folder.exists():
        raise SystemExit("product folder already exists: " + str(folder) + " (pick another --slug)")
    folder.mkdir(parents=True)

    shutil.copyfile(model, folder / model.name)
    preview_rel = ""
    if args.preview:
        target = folder / ("preview" + preview.suffix.lower())
        shutil.copyfile(Path(args.preview).expanduser(), target)
        preview_rel = str(target.relative_to(HERE))

    description = args.description.strip() or (
        "What it is, what it prints or plays like, and what is in the zip. "
        "Edit this before publishing - buyers read it."
    )
    meta = {
        "slug": slug,
        "title": args.title,
        "price": args.price,
        "category": args.category,
        "description": description,
        "formats": [model.suffix[1:].upper()],
        "tags": [t.strip() for t in args.tags.split(",") if t.strip()],
        "license": args.license,
    }
    (folder / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    entry = {k: meta[k] for k in ("slug", "title", "price", "category", "description",
                                 "formats", "tags", "license")}
    entry["preview"] = preview_rel
    entry["buy_url"] = ""
    products = [p for p in catalog.get("products", []) if p.get("slug") != slug]
    products.append(entry)
    catalog["products"] = products
    CATALOG.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")

    print(f"Product: {folder}")
    print(f"Catalog: {slug} added to catalog.json")
    if not preview_rel:
        print("  ! no preview yet - add a render before publishing (--preview)")
    print("\nNext:")
    print(f"  1. edit {folder / 'meta.json'} (description, tags)")
    print(f"  2. python3 package.py products/{slug}")
    print("  3. python3 build.py")
    print("  4. upload the zip to the checkout platform and put its URL in catalog.json (buy_url)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
