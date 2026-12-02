"""Style Kit + script → Remotion project and (optionally) an MP4."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from .analyze import STYLES

ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT / "engine"

ASPECT_SIZES: Dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "4:3": (1440, 1080),
}

STYLE_ALIASES = {
    "viral3d": "viral3d",
    "viral": "viral3d",
    "3d": "viral3d",
    "documentary": "documentary",
    "doc": "documentary",
    "kinetic": "kinetic",
    "typography": "kinetic",
    "cinematic": "cinematic",
    "minimal": "minimal",
    "explainer3d": "explainer3d",
    "isometric": "explainer3d",
    "explainer": "explainer3d",
    "iso": "explainer3d",
    "3d-explainer": "explainer3d",
}


def resolve_style(kit: Dict[str, Any], override: Optional[str] = None) -> str:
    if override:
        key = override.strip().lower()
        if key in STYLE_ALIASES:
            return STYLE_ALIASES[key]
    name = (kit.get("style") or {}).get("name", "viral3d")
    return STYLE_ALIASES.get(name, "viral3d")


def resolve_size(kit: Dict[str, Any], aspect: Optional[str], width: Optional[int], height: Optional[int]) -> tuple[int, int]:
    if width and height:
        return int(width), int(height)
    if aspect:
        if aspect not in ASPECT_SIZES:
            raise ValueError(f"Unknown aspect '{aspect}'. Use one of: {', '.join(ASPECT_SIZES)}")
        return ASPECT_SIZES[aspect]
    source_aspect = (kit.get("source") or {}).get("aspect")
    return ASPECT_SIZES.get(source_aspect, ASPECT_SIZES["9:16"])


def clean_lines(lines: List[str]) -> List[str]:
    result = []
    for line in lines:
        text = " ".join(str(line).strip().split())
        if text:
            result.append(text)
    return result


def build_isometric_palette(
    raw_palette: List[Dict[str, Any]], dark_hex: str, light_hex: str
) -> List[str]:
    """Palette order used by the isometric renderer.

    [paper, cool pastel, warm pastel, accent, ink, white]
    """
    def lum(item: Dict[str, Any]) -> float:
        return float(item.get("luminance") or 0)

    def sat(item: Dict[str, Any]) -> float:
        return float(item.get("saturation") or 0)

    paper_candidates = [item for item in raw_palette if lum(item) >= 0.62]
    paper = paper_candidates[0]["hex"] if paper_candidates else light_hex
    used = {paper}

    cool_candidates = [
        item
        for item in raw_palette
        if item["hex"] not in used and 0.35 <= lum(item) <= 0.85 and sat(item) < 0.45
    ]
    cool = cool_candidates[0]["hex"] if cool_candidates else "#9fb8c9"
    used.add(cool)

    warm_candidates = [
        item
        for item in raw_palette
        if item["hex"] not in used and 0.30 <= lum(item) <= 0.90 and sat(item) >= 0.08
    ]
    warm = warm_candidates[0]["hex"] if warm_candidates else "#d3b184"
    used.add(warm)

    accent_candidates = [item for item in raw_palette if item["hex"] not in used]
    accent = max(accent_candidates, key=sat)["hex"] if accent_candidates else "#3d8a63"

    ink = dark_hex if dark_hex != "#0b0714" else "#15171a"
    return [paper, cool, warm, accent, ink, "#ffffff"]


def build_props(
    kit: Dict[str, Any],
    lines: List[str],
    style: Optional[str] = None,
    aspect: Optional[str] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    fps: int = 30,
    max_seconds: float = 45.0,
) -> Dict[str, Any]:
    style_name = resolve_style(kit, style)
    resolved_width, resolved_height = resolve_size(kit, aspect, width, height)
    if style and style.strip():
        info = STYLES.get(style_name) or (kit.get("style") or {})
    else:
        info = kit.get("style") or STYLES.get(style_name) or {}

    text_lines = clean_lines(lines)
    if not text_lines:
        text_lines = [
            "HOOK: ye video rukne wali nahi hai",
            "Build the moment, then break the pattern",
            "Save this / follow for part 2",
        ]

    if style_name == "explainer3d":
        # the reference holds each scene for several seconds; keep the type calm too
        intro, outrow, per_line = 2.4, 3.2, 5.5
    else:
        intro, outrow, per_line = 1.6, 2.2, 2.4
    body_lines = max(0, len(text_lines) - 2)
    duration = min(max_seconds, max(8.0, intro + outrow + per_line * body_lines))
    duration_in_frames = int(round(duration * fps))

    raw_palette = [item for item in (kit.get("palette") or []) if item.get("hex")]
    by_luminance = sorted(raw_palette, key=lambda item: float(item.get("luminance") or 0))
    dark_candidates = [
        item
        for item in by_luminance
        if float(item.get("luminance") or 0) < 0.22 and float(item.get("saturation") or 0) < 0.5
    ]
    light_candidates = [
        item
        for item in by_luminance
        if float(item.get("luminance") or 0) > 0.72 and float(item.get("saturation") or 0) < 0.4
    ]
    dark_hex = dark_candidates[0]["hex"] if dark_candidates else "#0b0714"
    light_hex = light_candidates[-1]["hex"] if light_candidates else "#f4f0ff"

    if style_name == "explainer3d":
        palette = build_isometric_palette(raw_palette, dark_hex, light_hex)
    else:
        vivid = [item["hex"] for item in raw_palette if float(item.get("saturation") or 0) >= 0.25]
        fallbacks = ["#8b5cf6", "#ec4899", "#22d3ee", "#f59e0b"]
        for fallback in fallbacks:
            if len(vivid) >= 4:
                break
            if fallback not in vivid:
                vivid.append(fallback)
        palette = vivid[:4]
        palette.extend([dark_hex, light_hex])

    return {
        "title": text_lines[0],
        "lines": text_lines,
        "style": style_name,
        "palette": palette,
        "width": resolved_width,
        "height": resolved_height,
        "fps": fps,
        "durationInFrames": duration_in_frames,
        "displayFont": info.get("display_font") or "Anton",
        "bodyFont": info.get("body_font") or "Inter",
        "textCase": info.get("text_case") or "upper",
        "camera": info.get("camera") or "fast_zoom_pan",
        "transitions": info.get("transitions") or ["hard_cut"],
        "textAnimation": info.get("text_animation") or "kinetic_pop",
        "bpm": (kit.get("style") or {}).get("bpm"),
        "source": {
            "aspect": (kit.get("source") or {}).get("aspect"),
            "duration": (kit.get("source") or {}).get("duration"),
        },
    }


def write_project(
    out_dir: str | Path,
    props: Dict[str, Any],
    kit: Optional[Dict[str, Any]] = None,
    script: Optional[List[str]] = None,
) -> Dict[str, Path]:
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    props_path = out / "props.json"
    props_path.write_text(json.dumps(props, indent=2, ensure_ascii=False), encoding="utf-8")

    kit_path = out / "kit.json"
    if kit is not None:
        kit_path.write_text(json.dumps(kit, indent=2, ensure_ascii=False), encoding="utf-8")

    if script:
        (out / "script.txt").write_text("\n".join(script) + "\n", encoding="utf-8")

    readme = f"""# VibeKit project

- Style: **{props['style']}**
- Frame: **{props['width']}×{props['height']}** @ {props['fps']}fps
- Duration: **{props['durationInFrames'] / props['fps']:.1f}s** ({props['durationInFrames']} frames)

## Render

```bash
python -m vibekit render "{out}"
```

`props.json` is the portable style recipe. `kit.json` is the original extracted Style Kit.
Rendering draws a JPEG frame sequence with Remotion, then encodes `video.mp4` with ffmpeg.
"""
    (out / "README.md").write_text(readme, encoding="utf-8")

    return {"props": props_path, "kit": kit_path if kit is not None else None, "out": out}


BROWSER_CANDIDATES = [
    os.environ.get("VIBEKIT_BROWSER"),
    shutil.which("chromium-browser"),
    shutil.which("chromium"),
    shutil.which("google-chrome"),
    shutil.which("chrome"),
    "/data/user/0/ai.antigem/files/usr/bin/chromium-browser",
]


def find_browser() -> Optional[str]:
    for candidate in BROWSER_CANDIDATES:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def ensure_engine(install: bool = False) -> bool:
    if (ENGINE_DIR / "node_modules").is_dir():
        return True
    if not install:
        return False
    result = subprocess.run(
        ["npm", "install", "--no-audit", "--no-fund"],
        cwd=str(ENGINE_DIR),
        check=False,
    )
    return result.returncode == 0 and (ENGINE_DIR / "node_modules").is_dir()


def render_project(
    project_dir: str | Path,
    browser_executable: Optional[str] = None,
    log_path: Optional[Path] = None,
    concurrency: int = 1,
    scale: Optional[float] = None,
    audio_path: Optional[str | Path] = None,
) -> Path:
    project = Path(project_dir).resolve()
    props_path = project / "props.json"
    if not props_path.exists():
        raise FileNotFoundError(f"props.json not found in {project}")
    if not (ENGINE_DIR / "node_modules").is_dir():
        raise RuntimeError(
            "Remotion engine dependencies are not installed. Run: python -m vibekit setup"
        )

    props = json.loads(props_path.read_text(encoding="utf-8"))
    fps = int(props.get("fps") or 30)
    expected_frames = int(props.get("durationInFrames") or 0)

    # Remotion's bundled encoder does not support every platform (e.g. Android/arm64),
    # so we render a JPEG sequence and encode it with the system ffmpeg.
    frames_dir = project / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)

    output = project / "video.mp4"
    cli = ENGINE_DIR / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"
    if not cli.exists():
        raise RuntimeError(
            "Remotion CLI missing. Run: python -m vibekit setup"
        )
    command = [
        "node",
        str(cli),
        "render",
        "VibeVideo",
        str(frames_dir),
        "--sequence",
        "--image-format=jpeg",
        "--jpeg-quality=92",
        f"--props={props_path}",
        f"--concurrency={max(1, concurrency)}",
    ]
    if browser_executable is None:
        browser_executable = find_browser()
    if browser_executable:
        command.append(f"--browser-executable={browser_executable}")
    gl = os.environ.get("VIBEKIT_GL", "swangle")
    if gl:
        command.append(f"--gl={gl}")
    if scale is None:
        raw_scale = os.environ.get("VIBEKIT_SCALE")
        if raw_scale:
            try:
                scale = float(raw_scale)
            except ValueError:
                scale = None
    if scale and scale != 1:
        command.append(f"--scale={max(0.1, min(1.0, scale))}")

    log_handle = open(log_path, "w", encoding="utf-8") if log_path else None
    try:
        result = subprocess.run(
            command,
            cwd=str(ENGINE_DIR),
            stdout=log_handle or subprocess.PIPE,
            stderr=subprocess.STDOUT if log_handle else subprocess.PIPE,
            text=True,
            check=False,
        )
    finally:
        if log_handle:
            log_handle.close()

    if result.returncode != 0:
        parts = []
        if result.stdout:
            parts.append(result.stdout[-2000:])
        if result.stderr:
            parts.append(result.stderr[-2000:])
        details = "\n".join(parts)
        raise RuntimeError(f"Remotion render failed (exit {result.returncode}).\n{details}")

    first_frame = next(iter(sorted(frames_dir.glob("element-*.jpeg"))), None)
    if first_frame is None:
        raise RuntimeError("Remotion finished but no frames were written")

    # Remotion pads frame numbers based on the total count (element-0 vs element-000),
    # so normalise everything to frame-000000.jpeg before handing it to ffmpeg.
    by_number: Dict[int, Path] = {}
    for path in frames_dir.glob("element-*.jpeg"):
        match = re.fullmatch(r"element-(\d+)\.jpeg", path.name)
        if match:
            by_number[int(match.group(1))] = path
    if not by_number:
        raise RuntimeError("Remotion finished but frame names were not recognised")

    for old in frames_dir.glob("frame-*.jpeg"):
        old.unlink()
    ordered = [by_number[number] for number in sorted(by_number)]
    for index, path in enumerate(ordered):
        target = frames_dir / f"frame-{index:06d}.jpeg"
        if path != target:
            path.rename(target)
    for leftover in frames_dir.glob("element-*.jpeg"):
        leftover.unlink()

    rendered = len(ordered)
    if expected_frames and rendered < expected_frames:
        raise RuntimeError(f"Only {rendered}/{expected_frames} frames were rendered")

    encode = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-framerate",
        str(fps),
        "-start_number",
        "0",
        "-i",
        str(frames_dir / "frame-%06d.jpeg"),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output),
    ]
    result = subprocess.run(encode, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
    if result.returncode != 0 or not output.exists():
        raise RuntimeError(f"ffmpeg encode failed.\n{result.stderr[-2000:]}")

    if audio_path:
        audio = Path(audio_path).expanduser()
        if not audio.exists():
            raise FileNotFoundError(f"Audio file not found: {audio}")
        muxed = project / "video-with-audio.mp4"
        mux = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(output),
            "-i",
            str(audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(muxed),
        ]
        result = subprocess.run(mux, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"Audio mux failed.\n{result.stderr[-2000:]}")
        muxed.replace(output)

    return output


def zip_project(project_dir: str | Path) -> Path:
    project = Path(project_dir)
    target = project / "vibekit-project.zip"
    names = ["props.json", "kit.json", "README.md", "script.txt"]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            path = project / name
            if path.exists():
                archive.write(path, name)
        video = project / "video.mp4"
        if video.exists():
            archive.write(video, "video.mp4")
    return target
