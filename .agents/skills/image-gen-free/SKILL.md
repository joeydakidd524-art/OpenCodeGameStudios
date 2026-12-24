---
name: image-gen-free
description: Generate images when the built-in generate_image tool fails (e.g. "Invalid credential" on opencode/seedream or grok-imagine) or no provider key is available. Uses Pollinations.ai free no-key text-to-image (flux/turbo) via tools/gen_image.py. Use for posters, covers, illustrations and concept art on this device. Not for editing a user photo pixel-for-pixel (use PIL cartoonize/overlay locally for edits).
user-invocable: true
allowed-tools: Read, Glob, Grep, Write
---

# Free image generation (Pollinations, no key)

The harness `generate_image` tool routes through the `opencode` provider's
image models (`opencode/seedream-5.5`, `opencode/grok-imagine-image-2.0`).
If it returns **"Invalid credential"**, that is a host-side entitlement
problem — no skill can fix it. Fall back to this skill instead.

## Usage

```bash
python3 tools/gen_image.py "PROMPT" --out path.jpg --width 1024 --height 640 --seed 7 --model flux
```

- `--model flux` (default, slower/better) or `turbo` (faster)
- Prompt tip: describe style/subject/composition; say "no text" in the prompt
  and overlay any lettering yourself afterwards for exact spelling (PIL
  `ImageDraw.text` with DejaVuSans-Bold), as AI text rendering is unreliable.
- The script retries 3× (120s timeout each) and validates JPEG/PNG magic.

## Editing your own photo (cartoon remake etc.)

Pollinations is text-to-image only. For a photo you supply:
1. Cartoonize locally with PIL: median filter → posterize/quantize →
   saturation/contrast/sharpen → edge-ink composite (preserves likeness).
2. Overlay title text with PIL (glow pass: blurred colored text under sharp text).
3. Save variants sized for their use (icon 512², feature 1024×500, splash portrait).

## Other routes if you later get keys (not required)

- `GEMINI_API_KEY` (free tier from Google AI Studio) enables the installed
  `imagen` skill (`gemini-3-pro-image-preview`).
- `FAL_KEY` enables the installed `fal-generate` / `fal-image-edit` skills.
- Local ComfyUI/Stable Diffusion does not run usefully on this Android device
  (no GPU); only worth it on a desktop with a discrete GPU.

## 1. Workflow

Follow the skill's sections above in order.
