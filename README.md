# VibeKit

**Clone the vibe, not the video.**

VibeKit analyzes a viral / reference video and turns it into a reusable **Style Kit** — palette, pacing, cut rate, motion energy, BPM, typography and a prompt pack — then generates a **brand-new motion-graphics video** in that style with [Remotion](https://remotion.dev).

The original footage and audio are never reused. Only the measurable style DNA is transferred, so the output is your own content.

```
reference.mp4 ──► analyze ──► style-kit.json ──► generate ──► video.mp4
                              (portable recipe)              (+ props.json)
```

---

## What it extracts

| Signal | Method |
|---|---|
| Duration, fps, resolution, aspect | `ffprobe` |
| Scene cuts, cuts/min, average shot | ffmpeg scene detection |
| Motion energy (mean / p90 / series) | frame differencing on decoded gray frames |
| Dominant palette | Pillow octree quantisation over sampled frames |
| BPM, onsets, beat times | FFT spectral flux + autocorrelation (numpy only) |
| Style class | heuristic scoring over pacing / energy / saturation / luminance |
| Vision description *(optional)* | OpenRouter vision model on 4 sampled frames |

Style classes: `viral3d`, `kinetic`, `cinematic`, `documentary`, `minimal`, `explainer3d`.

`explainer3d` is the object-based one: bright pastel isometric scenes, flat-shaded props, a slow drifting camera and heavy black type. It is detected automatically for bright, low-saturation references with long shots, and can be forced with `--style explainer3d` (aliases: `isometric`, `explainer`).

Each kit contains `style-kit.json`, `style-kit.md`, `prompt-pack.txt`, and sampled `frames/`.

---

## Requirements

- Python 3.10+ with **numpy**, **Pillow**, **Flask** (and **yt-dlp** for links)
- **ffmpeg** + **ffprobe** on `PATH`
- **Node.js 18+** and a Chromium/Chrome binary for Remotion

```bash
cd vibekit
pip install -r requirements.txt
python -m vibekit setup          # installs the Remotion engine (npm)
```

If Remotion can't find a browser, point it at yours:

```bash
export VIBEKIT_BROWSER=/path/to/chromium
```

On devices where `node_modules/.bin` is not executable (common on Android), VibeKit invokes the Remotion CLI directly with `node`; no extra setup is needed. If WebGL misbehaves, set `VIBEKIT_GL=swiftshader` (default is `swangle`). On low-memory phones set `VIBEKIT_SCALE=0.5` (or pass `--scale 0.5`) to render at half resolution.

---

## CLI

```bash
# 1. Analyze a local file
python -m vibekit analyze ref.mp4 -o runs/my-kit

# ...or a link (YouTube, TikTok, Instagram, X, …)
python -m vibekit analyze "https://youtu.be/…" -o runs/my-kit

# optional AI vision pass (needs OPENROUTER_API_KEY)
python -m vibekit analyze ref.mp4 --vision

# 2. Generate a project from the kit
python -m vibekit generate runs/my-kit/style-kit.json \
  --script script.txt \
  --style viral3d --aspect 9:16 \
  --render -o runs/my-video

# with music, half-res for low-memory phones
python -m vibekit generate runs/my-kit/style-kit.json --script script.txt \
  --render --scale 0.5 --audio music.mp3 -o runs/my-video

# 3. Re-render an existing project
python -m vibekit render runs/my-video

# synthetic end-to-end smoke test
python -m vibekit demo
```

`script.txt` is one beat per line:

```text
HOOK: this changes everything
Three fast beats build the tension
Proof, payoff, pattern break
Follow for part 2
```

The first line is the hook, the last line becomes the CTA.

---

## Web UI

```bash
python -m vibekit web --port 5000
# open http://127.0.0.1:5000
```

Flow:

1. Upload a clip **or** paste a link → analysis progress.
2. Inspect the extracted Style Kit: style badge, palette swatches, reference frames, recipe and prompt pack.
3. Write the script, pick a style/frame, hit **Generate**.
4. Preview the MP4 in the browser and download the video, `props.json` or a project ZIP.

Job data lives under `runs/jobs/<id>/` so renders survive a page refresh.

---

## Output project

```
runs/my-video/
├── props.json     # portable style recipe consumed by Remotion
├── kit.json       # original Style Kit
├── script.txt
├── README.md
├── frames/        # rendered JPEG sequence (input for ffmpeg)
├── video.mp4      # if rendered
└── render.log     # render output
```

Rendering is done in two steps on purpose: Remotion draws a JPEG frame sequence (works everywhere), then the system **ffmpeg** encodes H.264 MP4. This avoids Remotion's bundled encoder, which does not support every platform (notably Android/arm64).

The Remotion composition (`engine/src/VibeVideo.tsx`) renders each style differently:

- **viral3d** — saturated gradient blobs, fast push-in camera, kinetic word pops, flashes
- **kinetic** — hard-cut word-by-word typography, alternating alignment, beat counters
- **cinematic** — letterboxing, dark grade, slow push, fade-up type
- **documentary** — clean lower-third feel, gentle push, restrained palette
- **minimal** — light background, static camera, quiet fades
- **explainer3d** — bright pastel isometric stage, flat-shaded SVG props (chip, labelled blocks, machine), slow camera drift, heavy black type

All variants share the kit palette, display/body fonts and CTA lockup.

---

## Honest limits

VibeKit is a **motion-graphics generator**, not an After Effects replacement:

- It reproduces *measurable style* (colour, pacing, energy, type), not shot-for-shot composition.
- The `explainer3d` variant draws primitive props (chip, labelled blocks, machine) in the reference's visual language; it does not recreate the reference's exact 3D models or scenes.
- Other variants are typography/graphics-led; there is no 3D asset import or per-shot editing timeline yet.
- The vision pass is optional and approximate; without it classification is heuristic.
- Render times depend on the device — a 1080×1920, 10–15 s clip is the sweet spot.
- Downloading from some platforms may require cookies / may be blocked by the platform.

---

## GitHub Actions (cloud render)

No server needed: `.github/workflows/render.yml` renders on GitHub's runners.

1. Open the repo → **Actions** → **VibeKit Render** → **Run workflow**.
2. Choose `demo` (synthetic clip) or `url` (paste a reference link), edit the script, pick style / aspect / scale.
3. Download the **vibekit-render** artifact: `video.mp4`, `props.json`, `style-kit.json`, prompt pack.

Public repos use free Actions minutes. For the AI vision pass, add `OPENROUTER_API_KEY` under **Settings → Secrets and variables → Actions**. A 10 s 1080p render usually takes a few minutes; `scale: 0.5` is faster.

## Copyright

VibeKit is built for **style transfer**: it never re-encodes or re-uploads the reference footage. Use it on references you have the right to study, and publish only your own generated output.

## Stack

Python (ffmpeg + numpy + Pillow + Flask) for analysis and orchestration · React + Remotion + TypeScript for rendering.
