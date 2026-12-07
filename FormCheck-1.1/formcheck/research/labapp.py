"""Blind annotation tool (separate from the exercise app).

    python -m formcheck lab --dir EXPERIMENT_FOLDER      # http://127.0.0.1:5001

The annotator watches each recording and marks every movement, partial
movements, tracking interruptions, the observed change onset and notes.
This server never reads the ``results`` folder, so system predictions cannot
be seen while labelling.
"""

from __future__ import annotations

import json
import webbrowser
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_from_directory

from .experiment import init
from .labels import (CHANGE_METRICS, EXERCISES, SCENARIOS, LabelError, export_csv, import_csv, label_path,
                     load_labels, save_label, validate)

VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
PAGE = Path(__file__).resolve().parent.parent / "web" / "lab.html"


def create_lab_app(exp_dir: str) -> Flask:
    exp = init(Path(exp_dir)).resolve()
    videos, labels_dir = exp / "videos", exp / "labels"
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

    def same_origin():
        origin = request.headers.get("Origin")
        if origin and origin.rstrip("/") != request.host_url.rstrip("/"):
            abort(403)

    @app.get("/")
    def index():
        return Response(PAGE.read_text(encoding="utf-8"), mimetype="text/html")

    @app.get("/api/meta")
    def meta():
        return jsonify(exercises=list(EXERCISES), scenarios=SCENARIOS, change_metrics=CHANGE_METRICS,
                       folder=str(exp))

    @app.get("/api/videos")
    def list_videos():
        by_video = {}
        for p in sorted(labels_dir.glob("*.json")):
            try:
                lab = json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                continue
            by_video.setdefault(lab.get("video_file", ""), []).append(
                {"label_id": lab.get("label_id"), "updated": lab.get("updated"), "annotator_id": lab.get("annotator_id"),
                 "movements": len(lab.get("movements") or [])})
        items = [{"file": v.name, "size_mb": round(v.stat().st_size / 1048576, 1), "labels": by_video.get(v.name, [])}
                 for v in sorted(videos.iterdir()) if v.suffix.lower() in VIDEO_EXT and v.is_file()]
        return jsonify(videos=items)

    @app.get("/video/<path:name>")
    def video(name):
        if "/" in name or "\\" in name or Path(name).suffix.lower() not in VIDEO_EXT:
            abort(404)
        return send_from_directory(videos, name, conditional=True)

    @app.get("/api/labels/<label_id>")
    def get_label(label_id):
        try:
            p = label_path(labels_dir, label_id)
        except LabelError:
            abort(404)
        if not p.exists():
            abort(404)
        return jsonify(json.loads(p.read_text(encoding="utf-8")))

    @app.post("/api/labels")
    def put_label():
        same_origin()
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Invalid JSON."), 400
        overwrite = bool(data.pop("_overwrite", False))
        try:
            validate(data)
            path = label_path(labels_dir, data["label_id"])
            if path.exists() and not overwrite:
                old = json.loads(path.read_text(encoding="utf-8"))
                if old.get("video_file") != data.get("video_file"):
                    return jsonify(error="A label with this ID already exists for another video."), 409
            save_label(labels_dir, data)
        except LabelError as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(ok=True, label_id=data["label_id"], updated=data["updated"])

    @app.post("/api/export")
    def export():
        same_origin()
        try:
            paths = export_csv(load_labels(labels_dir), exp / "reports" / "labels_csv")
        except LabelError as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(ok=True, files={k: p.name for k, p in paths.items()}, folder=str(paths["sets"].parent))

    @app.get("/download/labels/<name>")
    def download(name):
        if name not in ("sets.csv", "movements.csv"):
            abort(404)
        return send_from_directory(exp / "reports" / "labels_csv", name, as_attachment=True)

    @app.post("/api/import")
    def import_labels():
        same_origin()
        s, m = request.files.get("sets"), request.files.get("movements")
        if not s or not m:
            return jsonify(error="Choose sets.csv and movements.csv."), 400
        tmp = exp / "reports" / "_import"
        tmp.mkdir(parents=True, exist_ok=True)
        s.save(tmp / "sets.csv")
        m.save(tmp / "movements.csv")
        try:
            labels = import_csv(tmp / "sets.csv", tmp / "movements.csv")
        except (LabelError, KeyError, ValueError) as exc:
            return jsonify(error=f"Could not import: {exc}"), 400
        existing = [lab["label_id"] for lab in labels if label_path(labels_dir, lab["label_id"]).exists()]
        if existing and request.form.get("overwrite") != "1":
            return jsonify(error="These labels already exist: " + ", ".join(existing), existing=existing), 409
        for lab in labels:
            save_label(labels_dir, lab)
        return jsonify(ok=True, imported=len(labels))

    return app


def run_lab(exp_dir: str, port: int = 5001, open_browser: bool = True) -> None:
    app = create_lab_app(exp_dir)
    url = f"http://127.0.0.1:{port}/"
    print(f"Annotation tool for {Path(exp_dir).resolve()} at {url}  (Ctrl+C to stop)")
    print("Put recordings in the 'videos' folder. System results are never shown here.")
    if open_browser:
        webbrowser.open(url)
    app.run(host="127.0.0.1", port=port, threaded=True, debug=False, use_reloader=False)
