from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from . import __version__
from .analyze import analyze, fetch_video, load_kit
from .generate import (
    build_props,
    ensure_engine,
    render_project,
    write_project,
    zip_project,
)


def _read_script(path: str | None) -> list[str]:
    if not path:
        return []
    if path == "-":
        return [line for line in sys.stdin.read().splitlines() if line.strip()]
    return Path(path).read_text(encoding="utf-8").splitlines()


def cmd_analyze(args: argparse.Namespace) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    source: str | Path = args.video
    if str(args.video).startswith(("http://", "https://")):
        print("Downloading reference video…")
        source = fetch_video(args.video, out)

    print(f"Analyzing {source} …")
    kit = analyze(source, out, vision=args.vision, api_key=args.api_key, frame_count=args.frames)
    print(json.dumps(
        {
            "style": kit["style"]["name"],
            "confidence": kit["style"]["confidence"],
            "duration": kit["source"]["duration"],
            "aspect": kit["source"]["aspect"],
            "cuts_per_minute": kit["style"]["cuts_per_minute"],
            "bpm": kit["style"]["bpm"],
            "palette": [item["hex"] for item in kit["palette"][:5]],
            "frames": len(kit["frames"]),
            "output": str(out),
        },
        indent=2,
    ))
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    kit = load_kit(args.kit)
    lines = _read_script(args.script)
    props = build_props(
        kit,
        lines,
        style=args.style,
        aspect=args.aspect,
        width=args.width,
        height=args.height,
        fps=args.fps,
    )
    paths = write_project(args.out, props, kit, [line for line in lines if line.strip()])
    print(f"Project written: {paths['props']}")
    print(f"Kit copied:      {paths['kit']}")
    print(f"Style:           {props['style']}")
    print(f"Frame:           {props['width']}×{props['height']} @ {props['fps']}fps")
    print(f"Duration:        {props['durationInFrames'] / props['fps']:.1f}s")

    if args.render:
        if not ensure_engine(install=True):
            raise SystemExit("Engine install failed. Run: python -m vibekit setup")
        print("Rendering with Remotion…")
        video = render_project(
            Path(args.out),
            browser_executable=args.browser,
            concurrency=args.concurrency,
            scale=args.scale,
            audio_path=args.audio,
        )
        print(f"Video: {video}")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    if not ensure_engine(install=True):
        raise SystemExit("Engine install failed. Run: python -m vibekit setup")
    video = render_project(
        Path(args.project),
        browser_executable=args.browser,
        concurrency=args.concurrency,
        scale=args.scale,
        audio_path=args.audio,
    )
    print(f"Video: {video}")
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    print("Installing Remotion engine dependencies…")
    ok = ensure_engine(install=True)
    print("Engine ready." if ok else "Engine install failed.")
    return 0 if ok else 1


def cmd_web(args: argparse.Namespace) -> int:
    from .web import create_app

    app = create_app(args.data)
    app.run(host=args.host, port=args.port, debug=args.debug)
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    video = out / "demo.mp4"
    if not video.exists():
        print("Creating demo video with ffmpeg…")
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30:duration=12",
                "-f", "lavfi", "-i", "sine=frequency=220:duration=12",
                "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                str(video),
            ],
            check=True,
        )
    kit = analyze(video, out / "analysis")
    props = build_props(kit, ["DEMO HOOK", "Second beat goes here", "Follow for more"])
    write_project(out / "project", props, kit, ["DEMO HOOK", "Second beat goes here", "Follow for more"])
    print(json.dumps({"video": str(video), "kit": str(out / "analysis"), "project": str(out / "project")}, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vibekit", description="VibeKit — clone the vibe, not the video.")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    analyze_parser = sub.add_parser("analyze", help="Analyze a video and write a Style Kit")
    analyze_parser.add_argument("video", help="video file or URL")
    analyze_parser.add_argument("-o", "--out", default="runs/analyze", help="output directory")
    analyze_parser.add_argument("--frames", type=int, default=8, help="number of reference frames")
    analyze_parser.add_argument("--vision", action="store_true", help="add an OpenRouter vision description")
    analyze_parser.add_argument("--api-key", default=None, help="OpenRouter key (or OPENROUTER_API_KEY env)")
    analyze_parser.set_defaults(func=cmd_analyze)

    generate_parser = sub.add_parser("generate", help="Generate a Remotion project from a Style Kit")
    generate_parser.add_argument("kit", help="style-kit.json")
    generate_parser.add_argument("-o", "--out", default="runs/project", help="output directory")
    generate_parser.add_argument("--script", default=None, help="text file with one beat per line ('-' for stdin)")
    generate_parser.add_argument("--style", default=None, help="override style (viral3d, documentary, kinetic, cinematic, minimal)")
    generate_parser.add_argument("--aspect", default=None, help="9:16, 16:9, 1:1, 4:5, 4:3")
    generate_parser.add_argument("--width", type=int, default=None)
    generate_parser.add_argument("--height", type=int, default=None)
    generate_parser.add_argument("--fps", type=int, default=30)
    generate_parser.add_argument("--render", action="store_true", help="render MP4 immediately")
    generate_parser.add_argument("--browser", default=None, help="browser executable for Remotion")
    generate_parser.add_argument("--concurrency", type=int, default=1)
    generate_parser.add_argument("--scale", type=float, default=None, help="render scale 0.1–1.0 (lower = less memory)")
    generate_parser.add_argument("--audio", default=None, help="optional music/voice file to mux into the MP4")
    generate_parser.set_defaults(func=cmd_generate)

    render_parser = sub.add_parser("render", help="Render an existing project folder")
    render_parser.add_argument("project", help="project folder containing props.json")
    render_parser.add_argument("--browser", default=None)
    render_parser.add_argument("--concurrency", type=int, default=1)
    render_parser.add_argument("--scale", type=float, default=None, help="render scale 0.1–1.0")
    render_parser.add_argument("--audio", default=None, help="optional music/voice file to mux into the MP4")
    render_parser.set_defaults(func=cmd_render)

    setup_parser = sub.add_parser("setup", help="Install Remotion engine dependencies")
    setup_parser.set_defaults(func=cmd_setup)

    web_parser = sub.add_parser("web", help="Run the VibeKit web UI")
    web_parser.add_argument("--host", default="127.0.0.1")
    web_parser.add_argument("--port", type=int, default=5000)
    web_parser.add_argument("--data", default="runs")
    web_parser.add_argument("--debug", action="store_true")
    web_parser.set_defaults(func=cmd_web)

    demo_parser = sub.add_parser("demo", help="Create a synthetic demo video, analyze it and generate a project")
    demo_parser.add_argument("-o", "--out", default="runs/demo")
    demo_parser.set_defaults(func=cmd_demo)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
