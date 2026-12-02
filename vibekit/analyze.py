"""Video → reusable Style Kit.

The analysis is intentionally dependency-light: ffmpeg/ffprobe for decoding,
numpy + Pillow for colour/motion/audio maths. No OpenCV, no librosa.

What it extracts:
  * format metadata (duration, fps, aspect, resolution)
  * scene cuts + cut rate + average shot length
  * motion energy (mean / p90 / per-second series)
  * dominant colour palette
  * audio onset envelope + rough BPM
  * a heuristic style classification (viral3d / documentary / kinetic / cinematic / minimal / explainer3d)
  * a human-readable recipe + prompt pack
"""

from __future__ import annotations

import base64
import io
import json
import math
import os
import re
import subprocess
import tempfile
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

FFMPEG = os.environ.get("FFMPEG_BIN", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE_BIN", "ffprobe")

STYLES: Dict[str, Dict[str, Any]] = {
    "viral3d": {
        "label": "Viral 3D",
        "description": "Fast, saturated, high-energy 3D motion graphics with punchy cuts and kinetic type.",
        "display_font": "Anton",
        "body_font": "Inter",
        "text_case": "upper",
        "transitions": ["whip_pan", "flash_zoom", "hard_cut"],
        "camera": "fast_zoom_pan",
        "text_animation": "kinetic_pop",
    },
    "documentary": {
        "label": "Documentary",
        "description": "Slow, cinematic documentary pacing with restrained colour, lower thirds and gentle pushes.",
        "display_font": "Space Grotesk",
        "body_font": "Inter",
        "text_case": "title",
        "transitions": ["crossfade", "slow_zoom"],
        "camera": "slow_push_in",
        "text_animation": "type_on",
    },
    "kinetic": {
        "label": "Kinetic Typography",
        "description": "Bold word-by-word kinetic typography with hard cuts and rhythmic reveals.",
        "display_font": "Anton",
        "body_font": "Inter",
        "text_case": "upper",
        "transitions": ["hard_cut", "slide_wipe"],
        "camera": "handheld_drift",
        "text_animation": "word_pop",
    },
    "cinematic": {
        "label": "Cinematic",
        "description": "Dark, premium cinematic look with deep contrast, slow zooms and soft fades.",
        "display_font": "Space Grotesk",
        "body_font": "Inter",
        "text_case": "title",
        "transitions": ["fade", "slow_zoom"],
        "camera": "slow_push_in",
        "text_animation": "fade_up",
    },
    "minimal": {
        "label": "Minimal",
        "description": "Clean minimal motion design with lots of breathing room and subtle reveals.",
        "display_font": "Inter",
        "body_font": "Inter",
        "text_case": "sentence",
        "transitions": ["fade", "wipe"],
        "camera": "static",
        "text_animation": "fade_up",
    },
    "explainer3d": {
        "label": "Isometric Explainer",
        "description": "Bright pastel 3D-isometric explainer: flat-shaded objects on a paper stage, slow camera drift and heavy black type.",
        "display_font": "Inter",
        "body_font": "Inter",
        "text_case": "sentence",
        "transitions": ["crossfade", "slow_zoom"],
        "camera": "slow_isometric_drift",
        "text_animation": "fade_up",
    },
}


# --------------------------------------------------------------------------- #
# low level helpers
# --------------------------------------------------------------------------- #

def _run(cmd: List[str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )


def _eval_fraction(value: Optional[str], fallback: float = 30.0) -> float:
    if not value:
        return fallback
    try:
        if "/" in value:
            num, den = value.split("/", 1)
            return float(num) / float(den or 1)
        return float(value)
    except (ValueError, ZeroDivisionError):
        return fallback


def _aspect_label(width: int, height: int) -> str:
    if not width or not height:
        return "unknown"
    ratio = width / height
    if abs(ratio - 9 / 16) < 0.03:
        return "9:16"
    if abs(ratio - 16 / 9) < 0.03:
        return "16:9"
    if abs(ratio - 1) < 0.03:
        return "1:1"
    if abs(ratio - 4 / 5) < 0.03:
        return "4:5"
    if abs(ratio - 4 / 3) < 0.03:
        return "4:3"
    return f"{round(ratio, 2)}:1"


def _hex(rgb: np.ndarray) -> str:
    r, g, b = [int(max(0, min(255, round(float(v))))) for v in rgb[:3]]
    return f"#{r:02x}{g:02x}{b:02x}"


def _luminance(rgb: np.ndarray) -> float:
    r, g, b = (float(v) / 255.0 for v in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _saturation(rgb: np.ndarray) -> float:
    r, g, b = (float(v) / 255.0 for v in rgb[:3])
    mx, mn = max(r, g, b), min(r, g, b)
    return 0.0 if mx == 0 else (mx - mn) / mx


# --------------------------------------------------------------------------- #
# probe
# --------------------------------------------------------------------------- #

def probe_video(path: str | Path) -> Dict[str, Any]:
    result = _run(
        [
            FFPROBE,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        timeout=60,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr.decode('utf-8', 'replace')[:400]}")

    data = json.loads(result.stdout.decode("utf-8", "replace"))
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if video is None:
        raise RuntimeError("No video stream found in file")

    width = int(video.get("width") or 0)
    height = int(video.get("height") or 0)
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    fps = _eval_fraction(video.get("avg_frame_rate") or video.get("r_frame_rate"))

    return {
        "file": str(path),
        "duration": round(duration, 3),
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "aspect": _aspect_label(width, height),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name") if audio else None,
        "has_audio": audio is not None,
    }


# --------------------------------------------------------------------------- #
# frames + palette
# --------------------------------------------------------------------------- #

def extract_frames(
    video: str | Path,
    out_dir: str | Path,
    count: int = 8,
    duration: Optional[float] = None,
) -> List[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if duration is None:
        duration = probe_video(video)["duration"]
    if duration <= 0:
        duration = 1.0

    frames: List[Path] = []
    for index in range(count):
        # skip the very start/end where most videos have black frames
        position = duration * (0.06 + (0.88 * index / max(1, count - 1)))
        target = out / f"frame-{index + 1:02d}.jpg"
        result = _run(
            [
                FFMPEG,
                "-v",
                "error",
                "-ss",
                f"{position:.3f}",
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-vf",
                "scale=480:-2",
                "-q:v",
                "3",
                "-y",
                str(target),
            ],
            timeout=60,
        )
        if result.returncode == 0 and target.exists() and target.stat().st_size > 0:
            frames.append(target)
    return frames


def extract_palette(frames: List[Path], colors: int = 8) -> List[Dict[str, Any]]:
    if not frames:
        return []

    tiles = [Image.open(path).convert("RGB").resize((96, 96)) for path in frames]
    mosaic = Image.new("RGB", (96 * len(tiles), 96))
    for index, tile in enumerate(tiles):
        mosaic.paste(tile, (96 * index, 0))

    quantized = mosaic.quantize(colors=colors, method=Image.FASTOCTREE)
    palette = quantized.getpalette() or []
    counts = np.bincount(np.asarray(quantized).ravel(), minlength=colors)
    total = max(1, counts.sum())

    results: List[Dict[str, Any]] = []
    for index in range(colors):
        rgb = np.array(palette[index * 3 : index * 3 + 3], dtype=float)
        weight = float(counts[index]) / total
        if weight <= 0.01:
            continue
        results.append(
            {
                "hex": _hex(rgb),
                "weight": round(weight, 4),
                "luminance": round(_luminance(rgb), 4),
                "saturation": round(_saturation(rgb), 4),
            }
        )
    results.sort(key=lambda item: item["weight"], reverse=True)
    return results


# --------------------------------------------------------------------------- #
# cuts + motion
# --------------------------------------------------------------------------- #

def detect_cuts(video: str | Path, threshold: float = 0.3) -> List[float]:
    result = _run(
        [
            FFMPEG,
            "-hide_banner",
            "-i",
            str(video),
            "-filter:v",
            f"select='gt(scene,{threshold})',showinfo",
            "-an",
            "-f",
            "null",
            "-",
        ],
        timeout=600,
    )
    stderr = result.stderr.decode("utf-8", "replace")
    times = sorted({float(match) for match in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", stderr)})
    return [round(value, 3) for value in times if value > 0.05]


def motion_series(video: str | Path, meta: Dict[str, Any], sample_fps: int = 8) -> Dict[str, Any]:
    width = 160
    height = max(2, round(width * (meta["height"] or 9) / (meta["width"] or 16) / 2) * 2)
    result = _run(
        [
            FFMPEG,
            "-v",
            "error",
            "-i",
            str(video),
            "-vf",
            f"fps={sample_fps},scale={width}:{height},format=gray",
            "-an",
            "-f",
            "rawvideo",
            "-",
        ],
        timeout=600,
    )
    if result.returncode != 0:
        return {"mean": 0.0, "p90": 0.0, "max": 0.0, "series": []}

    frame_size = width * height
    raw = np.frombuffer(result.stdout, dtype=np.uint8)
    frame_count = len(raw) // frame_size
    if frame_count < 2:
        return {"mean": 0.0, "p90": 0.0, "max": 0.0, "series": []}

    frames = raw[: frame_count * frame_size].reshape(frame_count, frame_size).astype(np.int16)
    diffs = np.abs(np.diff(frames, axis=0)).mean(axis=1) / 255.0
    series = [round(float(value), 5) for value in diffs.tolist()]
    return {
        "mean": round(float(diffs.mean()), 5),
        "p90": round(float(np.percentile(diffs, 90)), 5),
        "max": round(float(diffs.max()), 5),
        "series": series,
        "sample_fps": sample_fps,
    }


# --------------------------------------------------------------------------- #
# audio
# --------------------------------------------------------------------------- #

def audio_features(video: str | Path) -> Dict[str, Any]:
    empty = {"has_audio": False, "bpm": None, "onsets": [], "beat_times": []}
    try:
        result = _run(
            [
                FFMPEG,
                "-v",
                "error",
                "-i",
                str(video),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "22050",
                "-f",
                "wav",
                "-",
            ],
            timeout=300,
        )
        if result.returncode != 0 or not result.stdout:
            return empty

        with wave.open(io.BytesIO(result.stdout), "rb") as handle:
            rate = handle.getframerate()
            channels = handle.getnchannels()
            sample_width = handle.getsampwidth()
            raw = handle.readframes(handle.getnframes())

        if sample_width != 2 or channels != 1:
            return empty

        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        # cap the analysis window so long references don't blow up memory
        max_samples = 240 * rate
        if len(samples) > max_samples:
            samples = samples[:max_samples]
        n_fft = 1024
        hop = 512
        if len(samples) < n_fft:
            return empty

        window = np.hanning(n_fft).astype(np.float32)
        view = np.lib.stride_tricks.sliding_window_view(samples, n_fft)[::hop]
        if len(view) < 2:
            return empty
        spectrum = np.abs(np.fft.rfft(view * window, axis=1))
        flux = np.maximum(0.0, np.diff(spectrum, axis=0)).sum(axis=1)
        if float(flux.max()) <= 1e-7:
            return {"has_audio": True, "bpm": None, "onsets": 0, "beat_times": []}
        flux = flux / (flux.max() + 1e-9)

        envelope_rate = rate / hop
        env = flux - flux.mean()
        autocorr = np.correlate(env, env, mode="full")[len(env) - 1 :]
        min_lag = max(1, int(envelope_rate * 60 / 200))
        max_lag = max(min_lag + 1, int(envelope_rate * 60 / 60))
        bpm: Optional[float] = None
        if max_lag < len(autocorr):
            lag = min_lag + int(np.argmax(autocorr[min_lag:max_lag]))
            if lag > 0:
                bpm = round(60.0 * envelope_rate / lag, 1)
                if bpm < 80:
                    bpm = round(bpm * 2, 1)

        threshold = float(flux.mean() + flux.std())
        peaks: List[int] = []
        min_gap = max(1, int(0.08 * envelope_rate))
        for index in range(1, len(flux) - 1):
            if flux[index] >= threshold and flux[index] >= flux[index - 1] and flux[index] > flux[index + 1]:
                if not peaks or index - peaks[-1] >= min_gap:
                    peaks.append(index)

        beat_times = [round((index + 1) / envelope_rate, 3) for index in peaks[:64]]
        return {
            "has_audio": True,
            "bpm": bpm,
            "onsets": len(peaks),
            "beat_times": beat_times,
        }
    except Exception:
        return empty


# --------------------------------------------------------------------------- #
# optional vision pass
# --------------------------------------------------------------------------- #

VISION_PROMPT = """You are a motion-design director. Look at these frames from a reference video.
Return ONLY compact JSON with keys: description (2 sentences), typography (string),
transitions (array of 2-4), camera (string), motion (string), mood (string).
No markdown, no extra text."""


def vision_describe(frames: List[Path], api_key: str) -> Optional[Dict[str, Any]]:
    if not frames or not api_key:
        return None

    content: List[Dict[str, Any]] = [{"type": "text", "text": VISION_PROMPT}]
    for frame in frames[:4]:
        encoded = base64.b64encode(frame.read_bytes()).decode("ascii")
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}})

    payload = {
        "model": os.environ.get("VIBEKIT_VISION_MODEL", "openai/gpt-4o-mini"),
        "messages": [{"role": "user", "content": content}],
        "max_tokens": 400,
        "temperature": 0.4,
    }
    import urllib.error
    import urllib.request

    request = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            data = json.loads(response.read().decode("utf-8"))
        text = (data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
        return json.loads(text)
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# classification + kit
# --------------------------------------------------------------------------- #

def classify(
    meta: Dict[str, Any],
    cuts: List[float],
    motion: Dict[str, Any],
    palette: List[Dict[str, Any]],
    audio: Dict[str, Any],
) -> Dict[str, Any]:
    duration = max(0.001, meta["duration"])
    cpm = len(cuts) / (duration / 60.0)
    avg_shot = duration / max(1, len(cuts) + 1)
    energy = motion["mean"]
    bpm = audio.get("bpm") or 0
    first = palette[0] if palette else {"luminance": 0.5, "saturation": 0.3}
    weights = [float(item.get("weight") or 0) for item in palette]
    weight_sum = sum(weights)
    mean_lum = (
        sum(float(item.get("luminance") or 0) * float(item.get("weight") or 0) for item in palette)
        / weight_sum
        if weight_sum > 0
        else 0.5
    )
    dark = mean_lum < 0.32
    saturated = np.mean([item["saturation"] for item in palette[:4]]) if palette else 0.3

    if cpm >= 28 or (energy >= 0.075 and cpm >= 18):
        style = "viral3d"
    elif meta["aspect"] == "16:9" and cpm <= 14:
        style = "documentary"
    elif cpm >= 18 and saturated >= 0.45:
        style = "kinetic"
    elif dark and energy < 0.05:
        style = "cinematic"
    elif (
        not dark
        and mean_lum >= 0.55
        and saturated <= 0.34
        and energy < 0.07
        and (cpm <= 8 or avg_shot >= 8)
        and len(palette) >= 5
    ):
        # bright, low-saturation, long-shot visuals read as scene-based 3D explainers
        style = "explainer3d"
    else:
        style = "minimal"

    info = STYLES[style]
    confidence = 0.55
    if style == "viral3d":
        confidence = min(0.95, 0.6 + min(0.35, (cpm - 28) / 80 + energy))
    elif style == "documentary":
        confidence = min(0.9, 0.6 + (14 - cpm) / 40)
    elif style == "kinetic":
        confidence = min(0.9, 0.6 + saturated / 3)
    elif style == "cinematic":
        confidence = min(0.9, 0.6 + (0.32 - mean_lum) * 2)
    elif style == "explainer3d":
        confidence = min(
            0.9,
            0.62
            + min(0.2, max(0.0, (avg_shot - 8) / 60))
            + max(0.0, 0.1 - saturated),
        )

    return {
        "name": style,
        "label": info["label"],
        "description": info["description"],
        "confidence": round(float(confidence), 2),
        "cuts_per_minute": round(cpm, 2),
        "avg_shot_seconds": round(avg_shot, 2),
        "energy": "high" if energy >= 0.06 else "medium" if energy >= 0.03 else "low",
        "bpm": bpm or None,
        "dark": bool(dark),
        "saturated": round(float(saturated), 3),
        "display_font": info["display_font"],
        "body_font": info["body_font"],
        "text_case": info["text_case"],
        "transitions": info["transitions"],
        "camera": info["camera"],
        "text_animation": info["text_animation"],
    }


def build_recipe(kit: Dict[str, Any]) -> List[str]:
    palette = [item["hex"] for item in kit["palette"][:4]]
    style = kit["style"]
    bpm = style.get("bpm")
    shot = style["avg_shot_seconds"]
    if style.get("name") == "explainer3d":
        return [
            "Build every beat as a bright, flat-shaded isometric scene: objects on a paper stage, not a text card.",
            f"Hold each scene ≈ {max(4.0, min(8.0, shot)):.1f}s and move the camera slowly (2–6% push), no hard cuts.",
            f"Palette: {', '.join(palette) if palette else 'pastel'} — pastel surfaces, one saturated accent, black ink.",
            "Type: heavy grotesque (Inter 800–900), sentence case, top-aligned at 6–8% of frame width.",
            "Animate the objects (bobbing spheres, a cart, falling parts) and keep the type still.",
            "Add paper grain, soft contact shadows and a light vignette; no neon glow, no chromatic aberration.",
        ] + (
            [f"Sync scene changes to the {bpm} BPM grid, but let each scene breathe for several bars."]
            if bpm
            else []
        )
    recipe = [
        f"Open on a 0.4s hit: scale from 1.15 → 1.0 with a fast ease-out and a white flash.",
        f"Keep the cut rate around {style['cuts_per_minute']} cuts/min (average shot ≈ {shot}s).",
        f"Use this palette: {', '.join(palette) if palette else 'auto'} — 70% base, 20% secondary, 10% accent.",
        f"Motion language: {style['camera']} with {style['text_animation']} typography.",
        f"Type: {style['display_font']} for display, {style['body_font']} for body; {style['text_case']} case.",
        "Add subtle grain, chromatic aberration on transitions, and a soft vignette.",
    ]
    if bpm:
        recipe.append(f"Lock cuts and text hits to the {bpm} BPM grid; emphasize the downbeat.")
    recipe.append("End on a clean CTA with a 1.2s logo lockup and a soft fade.")
    return recipe


def build_prompt_pack(kit: Dict[str, Any]) -> str:
    style = kit["style"]
    palette = ", ".join(item["hex"] for item in kit["palette"][:5])
    bpm = style.get("bpm") or "unknown"
    if style.get("name") == "explainer3d":
        return f"""VIBEKIT PROMPT PACK — ISOMETRIC EXPLAINER
==========================================

Style: {style['label']} — {style['description']}
Source: {kit['source']['aspect']}, {kit['source']['duration']}s, {kit['source']['fps']}fps
Palette: {palette}
Pacing: {style['cuts_per_minute']} cuts/min, avg shot {style['avg_shot_seconds']}s, energy {style['energy']}
Audio: {bpm} BPM

Use this prompt with an AI video/image tool or a human designer:
"Create a bright 3D-isometric explainer scene in a {kit['source']['aspect']} frame.
Flat-shaded, toy-like objects sit on a pale paper stage with soft contact shadows.
Use the palette {palette}: pastel surfaces, one saturated accent (lime/coral), black ink.
Camera drifts slowly across the scene (2–6% push), one idea per scene, no hard cuts.
Typography is a heavy black grotesque (Inter 800–900), sentence case, placed at the top
with generous whitespace. Animate the objects, not the words. Add paper grain and a
light vignette. Keep it clean, calm and factual — hook, explain, payoff, CTA."
"""
    return f"""VIBEKIT PROMPT PACK
===================

Style: {style['label']} — {style['description']}
Source: {kit['source']['aspect']}, {kit['source']['duration']}s, {kit['source']['fps']}fps
Palette: {palette}
Pacing: {style['cuts_per_minute']} cuts/min, avg shot {style['avg_shot_seconds']}s, energy {style['energy']}
Audio: {bpm} BPM, {kit['audio'].get('onsets', 0)} detected onsets
Camera: {style['camera']}
Transitions: {', '.join(style['transitions'])}
Typography: {style['display_font']} / {style['body_font']}, {style['text_case']} case
Text animation: {style['text_animation']}

Use this prompt with an AI video tool or a human editor:
"Create a {style['label'].lower()} motion-graphics sequence in a {kit['source']['aspect']} frame.
Use the palette {palette}. Keep the pacing at roughly {style['cuts_per_minute']} cuts per minute
and sync hits to a {bpm} BPM track. Camera: {style['camera']}. Transitions: {', '.join(style['transitions'])}.
Typography: {style['display_font']} display + {style['body_font']} body, {style['text_case']} case,
animated with {style['text_animation']}. Add grain, soft vignette and chromatic aberration on cuts.
Keep every shot purposeful: hook → build → payoff → CTA."
"""


def analyze(
    video: str | Path,
    out_dir: str | Path,
    vision: bool = False,
    api_key: Optional[str] = None,
    frame_count: int = 8,
) -> Dict[str, Any]:
    video = Path(video)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    meta = probe_video(video)
    frames = extract_frames(video, out / "frames", count=frame_count, duration=meta["duration"])
    cuts = detect_cuts(video)
    motion = motion_series(video, meta)
    palette = extract_palette(frames)
    audio = audio_features(video)
    style = classify(meta, cuts, motion, palette, audio)

    kit: Dict[str, Any] = {
        "version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "file": video.name,
            "duration": meta["duration"],
            "width": meta["width"],
            "height": meta["height"],
            "fps": meta["fps"],
            "aspect": meta["aspect"],
            "video_codec": meta["video_codec"],
            "audio_codec": meta["audio_codec"],
        },
        "style": style,
        "palette": palette,
        "motion": {
            "mean": motion["mean"],
            "p90": motion["p90"],
            "max": motion["max"],
        },
        "cuts": cuts[:120],
        "audio": audio,
        "frames": [str(path.relative_to(out)) for path in frames],
        "recipe": [],
        "prompt_pack": "",
    }

    if vision:
        key = api_key or os.environ.get("OPENROUTER_API_KEY", "").strip()
        described = vision_describe(frames, key) if key else None
        if described:
            kit["vision"] = described
            if described.get("description"):
                kit["style"]["description"] = described["description"]
            if described.get("transitions"):
                kit["style"]["transitions"] = described["transitions"][:4]
            if described.get("camera"):
                kit["style"]["camera"] = described["camera"]
            if described.get("motion"):
                kit["style"]["text_animation"] = described.get("motion")

    kit["recipe"] = build_recipe(kit)
    kit["prompt_pack"] = build_prompt_pack(kit)

    (out / "style-kit.json").write_text(json.dumps(kit, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "prompt-pack.txt").write_text(kit["prompt_pack"], encoding="utf-8")
    (out / "style-kit.md").write_text(render_markdown(kit), encoding="utf-8")
    return kit


def render_markdown(kit: Dict[str, Any]) -> str:
    style = kit["style"]
    palette_rows = "\n".join(
        f"| `{item['hex']}` | {round(item['weight'] * 100, 1)}% | {round(item['saturation'], 2)} |"
        for item in kit["palette"]
    )
    recipe = "\n".join(f"{index + 1}. {step}" for index, step in enumerate(kit["recipe"]))
    return f"""# VibeKit — {style['label']}

> {style['description']}

## Source
- File: `{kit['source']['file']}`
- Duration: {kit['source']['duration']}s
- Frame: {kit['source']['width']}×{kit['source']['height']} ({kit['source']['aspect']})
- FPS: {kit['source']['fps']}
- Audio: {kit['source']['audio_codec'] or 'none'}

## Style DNA
- **Style:** {style['label']} (`{style['name']}`), confidence {style['confidence']}
- **Pacing:** {style['cuts_per_minute']} cuts/min · avg shot {style['avg_shot_seconds']}s · energy {style['energy']}
- **BPM:** {style.get('bpm') or 'unknown'}
- **Camera:** {style['camera']}
- **Transitions:** {', '.join(style['transitions'])}
- **Type:** {style['display_font']} / {style['body_font']} · {style['text_case']}
- **Text animation:** {style['text_animation']}
- **Motion energy:** mean {kit['motion']['mean']}, p90 {kit['motion']['p90']}

## Palette
| Color | Weight | Saturation |
|---|---|---|
{palette_rows}

## Recipe
{recipe}

## Prompt pack
```text
{kit['prompt_pack']}
```
"""


def load_kit(path: str | Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fetch_video(url: str, out_dir: str | Path) -> Path:
    """Download a reference video with yt-dlp (optional dependency)."""
    try:
        import yt_dlp
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("yt-dlp missing hai. Install: pip install yt-dlp") from exc

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    options = {
        "outtmpl": str(out / "source.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
    }
    last_error: Optional[Exception] = None
    for fmt in (
        "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
        "bestvideo+bestaudio/best",
        "best",
    ):
        try:
            with yt_dlp.YoutubeDL({**options, "format": fmt}) as downloader:
                downloader.extract_info(url, download=True)
            break
        except Exception as exc:  # try the next format
            last_error = exc
    else:
        raise RuntimeError(f"Download failed: {last_error}")

    candidates = sorted(out.glob("source.*"), key=lambda path: path.stat().st_size, reverse=True)
    if not candidates:
        raise RuntimeError("Download failed: no file produced")
    return candidates[0]
