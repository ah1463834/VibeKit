"""Flask web UI for VibeKit: upload/link → Style Kit → generated video."""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from flask import Flask, abort, jsonify, render_template, request, send_file

from .analyze import analyze, fetch_video, load_kit
from .generate import (
    build_props,
    ensure_engine,
    render_project,
    write_project,
    zip_project,
)

MAX_UPLOAD = 1024 * 1024 * 1024  # 1 GB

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


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class JobStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.jobs: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        for path in sorted(self.root.glob("*/job.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if data.get("id"):
                if data.get("status") in {"queued", "running"}:
                    data["status"] = "error"
                    data["stage"] = "error"
                    data["error"] = "Interrupted by a server restart. Run the analysis again."
                    data["message"] = data["error"]
                self.jobs[data["id"]] = data

    def dir(self, job_id: str) -> Path:
        return self.root / job_id

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self.lock:
            job = self.jobs.get(job_id)
            return json.loads(json.dumps(job)) if job else None

    def create(self, name: str = "") -> Dict[str, Any]:
        job_id = uuid.uuid4().hex[:12]
        job = {
            "id": job_id,
            "created_at": _now(),
            "status": "queued",
            "stage": "queued",
            "progress": 0,
            "message": "Waiting to start…",
            "error": None,
            "source_name": name,
            "source_url": None,
            "has_kit": False,
            "has_project": False,
            "has_video": False,
            "style": None,
        }
        self.dir(job_id).mkdir(parents=True, exist_ok=True)
        with self.lock:
            self.jobs[job_id] = job
            self._flush(job)
        return dict(job)

    def update(self, job_id: str, **fields: Any) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return
            job.update(fields)
            self._flush(job)

    def _flush(self, job: Dict[str, Any]) -> None:
        path = self.dir(job["id"]) / "job.json"
        path.write_text(json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8")

    def all(self) -> list:
        with self.lock:
            jobs = [json.loads(json.dumps(job)) for job in self.jobs.values()]
        jobs.sort(key=lambda item: item.get("created_at", ""), reverse=True)
        return jobs


def create_app(data_dir: str | Path = "runs") -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD

    store = JobStore(Path(data_dir).resolve() / "jobs")
    app.config["STORE"] = store

    def analyze_worker(job_id: str, source: Path, vision: bool) -> None:
        try:
            store.update(
                job_id,
                status="running",
                stage="analyzing",
                progress=15,
                message="Probing the reference video…",
            )
            out = store.dir(job_id) / "analysis"
            kit = analyze(source, out, vision=vision, api_key=os.environ.get("OPENROUTER_API_KEY"), frame_count=8)
            store.update(
                job_id,
                status="analyzed",
                stage="analyzed",
                progress=100,
                message="Style Kit ready.",
                has_kit=True,
                style=kit["style"]["name"],
                kit_summary={
                    "style": kit["style"]["name"],
                    "label": kit["style"]["label"],
                    "confidence": kit["style"]["confidence"],
                    "cuts_per_minute": kit["style"]["cuts_per_minute"],
                    "bpm": kit["style"]["bpm"],
                    "aspect": kit["source"]["aspect"],
                    "duration": kit["source"]["duration"],
                    "palette": [item["hex"] for item in kit["palette"][:6]],
                },
            )
        except Exception as exc:
            traceback.print_exc()
            store.update(
                job_id,
                status="error",
                stage="error",
                progress=100,
                error=str(exc),
                message=f"Analysis failed: {exc}",
            )

    def generate_worker(
        job_id: str,
        lines: list,
        style: Optional[str],
        aspect: Optional[str],
        render: bool,
    ) -> None:
        try:
            directory = store.dir(job_id)
            kit = load_kit(directory / "analysis" / "style-kit.json")
            props = build_props(kit, lines, style=style, aspect=aspect)
            project = directory / "project"
            write_project(project, props, kit, lines)

            store.update(
                job_id,
                status="running",
                stage="building" if render else "built",
                progress=30 if render else 100,
                message="Building the Remotion project…",
                has_project=True,
                error=None,
            )
            if not render:
                store.update(
                    job_id,
                    status="done",
                    stage="done",
                    progress=100,
                    message="Project ready (render skipped).",
                )
                return

            if not ensure_engine(install=True):
                raise RuntimeError("Remotion engine is not installed. Run: python -m vibekit setup")

            store.update(
                job_id,
                stage="rendering",
                progress=45,
                message="Rendering frames with Remotion… (this takes a while)",
            )
            video = render_project(
                project,
                browser_executable=find_browser(),
                log_path=project / "render.log",
                concurrency=1,
            )
            store.update(
                job_id,
                status="done",
                stage="done",
                progress=100,
                message="Video rendered.",
                has_video=True,
                video_name=video.name,
                render_options={"style": props["style"], "width": props["width"], "height": props["height"], "fps": props["fps"]},
            )
        except Exception as exc:
            traceback.print_exc()
            detail = str(exc)
            log = store.dir(job_id) / "project" / "render.log"
            if log.exists():
                detail = detail + "\n\n" + log.read_text(encoding="utf-8", errors="replace")[-2500:]
            store.update(
                job_id,
                status="error",
                stage="error",
                progress=100,
                error=detail,
                message=f"Generation failed: {exc}",
            )

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.post("/api/analyze")
    def api_analyze():
        url = (request.form.get("url") or "").strip()
        upload = request.files.get("video")
        if not url and not upload:
            return jsonify({"error": "Provide a video file or a link."}), 400
        if url and upload:
            return jsonify({"error": "Provide either a file or a link, not both."}), 400

        vision = (request.form.get("vision") or "").lower() in {"1", "true", "on", "yes"}
        name = upload.filename if upload else url
        if upload:
            filename = Path(upload.filename or "source.mp4").name
            if not filename:
                filename = "source.mp4"
        job = store.create(name or "reference")
        directory = store.dir(job["id"])
        target: Optional[Path] = None
        if upload:
            suffix = Path(filename).suffix or ".mp4"
            if not re.fullmatch(r"\.[A-Za-z0-9]{1,5}", suffix):
                suffix = ".mp4"
            target = directory / f"upload{suffix}"
            upload.save(target)

        def start() -> None:
            try:
                if target is not None:
                    analyze_worker(job["id"], target, vision)
                else:
                    store.update(
                        job["id"],
                        status="running",
                        stage="downloading",
                        progress=8,
                        message="Downloading the reference video…",
                        source_url=url,
                    )
                    source = fetch_video(url, directory / "download")
                    analyze_worker(job["id"], source, vision)
            except Exception as exc:
                traceback.print_exc()
                store.update(
                    job["id"],
                    status="error",
                    stage="error",
                    progress=100,
                    error=str(exc),
                    message=f"Download failed: {exc}",
                )

        threading.Thread(target=start, daemon=True).start()
        return jsonify({"job": job}), 202

    @app.get("/api/jobs")
    def api_jobs():
        return jsonify({"jobs": store.all()})

    @app.get("/api/jobs/<job_id>")
    def api_job(job_id: str):
        job = store.get(job_id)
        if not job:
            abort(404)
        return jsonify(job)

    @app.get("/api/jobs/<job_id>/kit")
    def api_kit(job_id: str):
        job = store.get(job_id)
        if not job:
            abort(404)
        path = store.dir(job_id) / "analysis" / "style-kit.json"
        if not path.exists():
            return jsonify({"error": "Kit not ready yet."}), 404
        return jsonify(load_kit(path))

    @app.get("/api/jobs/<job_id>/frame/<name>")
    def api_frame(job_id: str, name: str):
        job = store.get(job_id)
        if not job:
            abort(404)
        path = (store.dir(job_id) / "analysis" / "frames" / Path(name).name)
        if not path.exists():
            abort(404)
        return send_file(path, mimetype="image/jpeg")

    @app.post("/api/jobs/<job_id>/generate")
    def api_generate(job_id: str):
        job = store.get(job_id)
        if not job:
            abort(404)
        payload = request.get_json(silent=True) or {}
        lines = [str(line).strip() for line in (payload.get("lines") or []) if str(line).strip()]
        if not lines:
            return jsonify({"error": "Write at least one line of script."}), 400
        style = payload.get("style") or None
        aspect = payload.get("aspect") or None
        render = bool(payload.get("render", True))

        if (store.dir(job_id) / "project").exists() and job.get("has_video"):
            # keep the previous render available under a numbered folder
            old = store.dir(job_id) / "project"
            index = 2
            while (store.dir(job_id) / f"project-{index}").exists():
                index += 1
            shutil.move(str(old), str(store.dir(job_id) / f"project-{index}"))

        store.update(
            job_id,
            status="running",
            stage="generating",
            progress=5,
            message="Preparing the generation…",
            has_video=False,
            error=None,
        )
        threading.Thread(
            target=generate_worker,
            args=(job_id, lines, style, aspect, render),
            daemon=True,
        ).start()
        return jsonify({"job": store.get(job_id)}), 202

    @app.get("/api/jobs/<job_id>/video")
    def api_video(job_id: str):
        job = store.get(job_id)
        if not job:
            abort(404)
        path = store.dir(job_id) / "project" / "video.mp4"
        if not path.exists():
            abort(404)
        return send_file(path, mimetype="video/mp4", conditional=True)

    @app.get("/api/jobs/<job_id>/download")
    def api_download(job_id: str):
        job = store.get(job_id)
        if not job:
            abort(404)
        project = store.dir(job_id) / "project"
        if not (project / "props.json").exists():
            abort(404)
        archive = zip_project(project)
        return send_file(archive, as_attachment=True, download_name=f"vibekit-{job_id}.zip")

    @app.get("/api/jobs/<job_id>/props")
    def api_props(job_id: str):
        job = store.get(job_id)
        if not job:
            abort(404)
        path = store.dir(job_id) / "project" / "props.json"
        if not path.exists():
            abort(404)
        return send_file(path, as_attachment=True, download_name="props.json")

    @app.get("/api/health")
    def api_health():
        return jsonify(
            {
                "ok": True,
                "browser": find_browser(),
                "engine": (Path(__file__).resolve().parent.parent / "engine" / "node_modules").is_dir(),
            }
        )

    return app
