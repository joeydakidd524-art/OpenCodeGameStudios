#!/usr/bin/env python3
"""Generate an image via Pollinations.ai (free, no API key).

Usage:
  python3 tools/gen_image.py "PROMPT" --out path.jpg [--width 1024] [--height 768] [--seed 7] [--model flux|turbo]

Pollinations serves text-to-image at https://image.pollinations.ai/prompt/{prompt}
with models flux (default, better) / turbo (faster). No reference-image editing:
for edits of your own photo, cartoonize locally with PIL instead (see
.agents/skills/image-gen-free/SKILL.md) or overlay text afterwards.
Retries 3x with backoff; validates JPEG/PNG magic bytes before accepting.
"""
import argparse
import sys
import time
import urllib.parse
import urllib.request

def main() -> int:
    ap = argparse.ArgumentParser(description="Generate an image via Pollinations (no key).")
    ap.add_argument("prompt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--width", type=int, default=1024)
    ap.add_argument("--height", type=int, default=768)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--model", default="flux", choices=["flux", "turbo"])
    args = ap.parse_args()

    q = urllib.parse.quote(args.prompt, safe="")
    url = (f"https://image.pollinations.ai/prompt/{q}"
           f"?width={args.width}&height={args.height}&seed={args.seed}&model={args.model}&nologo=true")
    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Android; Termux) gen_image.py"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            if data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n":
                with open(args.out, "wb") as f:
                    f.write(data)
                print(f"saved {args.out} ({len(data)} bytes, model={args.model}, seed={args.seed})")
                return 0
            last_err = f"unexpected content-type/length {len(data)}: {data[:80]!r}"
        except Exception as e:  # noqa: BLE001 - retry loop CLI
            last_err = str(e)
        print(f"attempt {attempt+1} failed: {last_err}", file=sys.stderr)
        time.sleep(4 * (attempt + 1))
    print(f"FAILED after 3 attempts: {last_err}", file=sys.stderr)
    return 1

if __name__ == "__main__":
    raise SystemExit(main())
