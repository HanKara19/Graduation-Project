"""Local web interface.

    python -m formcheck app          # opens http://127.0.0.1:5000

Three ways to analyse a set:
  * Upload video  - a recording from a phone or camera
  * Live camera   - record a set with the webcam and see feedback while exercising
  * Demo          - synthetic test data, works without a camera

The server only listens on this computer (127.0.0.1).
"""

from __future__ import annotations

import time
import math
import shutil
import threading
import uuid
import webbrowser
from pathlib import Path

from flask import Flask, Response, abort, jsonify, redirect, request, send_from_directory

from .jobs import Job, JobRegistry
from .profiles import ProfileStore
from .exercises import get_exercise
from .history import history_entries, archived_directory, ARCHIVE_FILES, compare_entries

ALLOWED_VIDEO = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
PAGE_FILE = Path(__file__).resolve().parent / "web" / "index.html"


CAMERA_URL_SCHEMES = ("http://", "https://", "rtsp://")


def parse_camera(index, url=""):
    """A camera is either a device index 0-9 or (v1.2) the stream address of a
    phone camera app such as IP Webcam or DroidCam (http/https/rtsp only)."""
    url = (url or "").strip()
    if url:
        if len(url) > 300 or not url.lower().startswith(CAMERA_URL_SCHEMES) or any(c.isspace() for c in url):
            raise ValueError("Invalid camera address")
        return url
    device = int(index)
    if not 0 <= device <= 9:
        raise ValueError("Invalid camera index")
    return device


def create_app(out_base: str = "results", model: str = "full", camera: int = 0, calibration_dir=None) -> Flask:
    # Shared UI assets (theme tokens, scripts, language files) are local files: no CDN.
    app = Flask(__name__, static_folder=str(PAGE_FILE.parent / "static"), static_url_path="/static")
    # Calibrated check thresholds (1.4), if `formcheck calibrate --apply` wrote any; else built-in values.
    from .exercises import apply_calibration
    from .pose import DEFAULT_MODEL_DIR
    apply_calibration(calibration_dir or DEFAULT_MODEL_DIR)
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024  # 1 GB
    out_base_path = Path(out_base).resolve()
    upload_dir = out_base_path / "uploads"
    jobs = JobRegistry()
    profiles = ProfileStore(out_base_path)
    archive_lock = threading.Lock()

    def completed_rows():
        from .history import load_references
        refs = set(load_references(out_base_path).values())
        rows = history_entries(out_base_path)
        for r in rows:
            r["is_reference"] = r["id"] in refs
        return [r for r in rows if (j := jobs.get(r["id"].rsplit("_", 1)[-1])) is None or j.state == "done"]

    @app.before_request
    def protect_mutations():
        if request.method == "POST":
            origin = request.headers.get("Origin")
            if origin and origin.rstrip("/") != request.host_url.rstrip("/"):
                abort(403)

    @app.errorhandler(413)
    def too_large(_exc):
        return jsonify(error="Video exceeds the 1 GB upload limit.", code="too_large"), 413

    @app.get("/")
    def index():
        return Response(PAGE_FILE.read_text(encoding="utf-8"), mimetype="text/html")

    @app.get("/history")
    @app.get("/progress")
    def history_page():
        return Response(PAGE_FILE.with_name("history.html").read_text(encoding="utf-8"), mimetype="text/html")

    @app.get("/research")
    def research_page():
        # Detailed analysis of saved sessions. The blind annotation tool (lab.html, port 5001)
        # is a separate app and is deliberately not reachable from here.
        return Response(PAGE_FILE.with_name("research.html").read_text(encoding="utf-8"), mimetype="text/html")

    @app.get("/api/profiles")
    def profile_list():
        return jsonify(**profiles.list(), defaults={"camera": camera, "model": model})

    @app.post("/api/profiles")
    def create_profile():
        data = request.get_json(silent=True)
        try:
            return jsonify(profiles.create_profile(data.get("name") if isinstance(data, dict) else None)), 201
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

    @app.post("/api/workouts")
    def create_workout():
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("profile_id"), str):
            return jsonify(error="Choose a profile."), 400
        try:
            return jsonify(profiles.create_workout(data["profile_id"], data.get("name"))), 201
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

    @app.get("/api/history")
    def history():
        return jsonify(sessions=completed_rows())

    @app.get("/api/history.csv")
    def history_csv_export():
        from .history import history_csv
        body = history_csv(completed_rows())
        return Response(body, mimetype="text/csv; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=formcheck_sessions.csv"})

    @app.get("/api/personal/<session_id>")
    def personal(session_id):
        from .history import personal_comparison
        if archived_directory(out_base_path, session_id) is None:
            abort(404)
        res = personal_comparison(out_base_path, session_id)
        if res is None:
            abort(404)
        return jsonify(res)

    @app.get("/api/reference/<session_id>")
    def reference_get(session_id):
        from .history import reference_comparison
        if archived_directory(out_base_path, session_id) is None:
            abort(404)
        res = reference_comparison(out_base_path, session_id)
        if res is None:
            abort(404)
        return jsonify(res)

    @app.post("/api/reference/<session_id>")
    def reference_set(session_id):
        from .history import set_reference
        if archived_directory(out_base_path, session_id) is None:
            abort(404)
        try:
            set_reference(out_base_path, session_id, request.form.get("on", "1") == "1")
        except KeyError:
            abort(404)
        except ValueError as exc:
            return jsonify(error=str(exc), code="not_allowed"), 400
        return jsonify(ok=True)

    @app.get("/api/workout_report/<workout_id>.pdf")
    def workout_report(workout_id):
        from .workout_report import create_workout_pdf
        if not workout_id.isalnum() and not all(c.isalnum() or c in "-_" for c in workout_id):
            abort(404)
        lang = "tr" if request.args.get("lang") == "tr" else "en"
        try:
            pdf = create_workout_pdf(out_base_path, workout_id, lang)
        except KeyError:
            abort(404)
        name = f"formcheck_workout_{'rapor' if lang == 'tr' else 'report'}.pdf"
        return Response(pdf, mimetype="application/pdf", headers={"Content-Disposition": f"attachment; filename={name}"})

    @app.get("/api/rules")
    def rules():
        from .exercises import CALIBRATION, rule_thresholds
        return jsonify(thresholds=rule_thresholds(), calibration=CALIBRATION)

    @app.get("/api/compare")
    def compare():
        try:
            return jsonify(compare_entries(completed_rows(), request.args.get("left"), request.args.get("right")))
        except ValueError as exc:
            return jsonify(error=str(exc)), 400

    @app.post("/api/history/<session_id>/delete")
    def delete_session(session_id):
        # Explicit JSON confirmation, same-origin browser request. Never accept a path.
        origin = request.headers.get("Origin")
        if origin and origin.rstrip('/') != request.host_url.rstrip('/'):
            abort(403)
        if not request.is_json or request.get_json(silent=True) != {"confirm": session_id}:
            return jsonify(error="Confirmation required."), 400
        with archive_lock:
            path = archived_directory(out_base_path, session_id)
            if path is None:
                abort(404)
            job_id = session_id.rsplit("_", 1)[-1]
            j = jobs.get(job_id)
            if j is not None and j.state != "done":
                return jsonify(error="Session is active."), 409
            try:
                shutil.rmtree(path)
            except OSError:
                return jsonify(error="Could not delete all session files."), 500
            jobs.remove(job_id)
        return jsonify(ok=True)

    @app.get("/api/ml/<session_id>")
    def ml_prediction(session_id):
        """Experimental good/bad form estimate (1.2) if a model was trained with `formcheck ml train`."""
        from .pose import DEFAULT_MODEL_DIR
        from .research.ml import predict
        path = archived_directory(out_base_path, session_id)
        if path is None:
            abort(404)
        exercise = session_id.split("_")[1]
        model_file = Path(app.config.get("ML_MODEL_DIR") or DEFAULT_MODEL_DIR) / f"ml_{exercise}.json"
        if not model_file.is_file():
            return jsonify(available=False, reason="no_model")
        try:
            res = predict(model_file, path)
        except (OSError, ValueError, KeyError):
            return jsonify(available=False, reason="error")
        return jsonify(available=res is not None, reason=None if res else "too_few_reps", **(res or {}))

    @app.get("/archive/<session_id>/<name>")
    def archive(session_id, name):
        path = archived_directory(out_base_path, session_id)
        if path is None or name not in ARCHIVE_FILES or (path / name).is_symlink():
            abort(404)
        job = jobs.get(session_id.rsplit("_", 1)[-1])
        if job is not None and job.state != "done":
            abort(404)
        return send_from_directory(path, name)

    @app.post("/api/start")
    def start():
        kind = request.form.get("kind", "demo")
        exercise = request.form.get("exercise", "squat")
        if exercise == "auto":
            # Automatic recognition (1.2) needs movement before the analysis can start,
            # which the live starting-position check cannot wait for: uploads and demo only.
            if kind == "live":
                return jsonify(error="Automatic recognition works for uploaded videos and the demo.", code="auto_live"), 400
        else:
            try:
                exercise = get_exercise(exercise).name
            except ValueError as exc:
                return jsonify(error=str(exc), code="bad_exercise"), 400
        try:
            baseline = max(2, min(6, int(request.form.get("baseline", 3))))
            raw_countdown = float(request.form.get("countdown", 5))
            if not math.isfinite(raw_countdown):
                raise ValueError("Invalid countdown")
            countdown = max(0.0, min(15.0, raw_countdown))
            persistence = int(request.form.get("persistence", 2))
            warmup = int(request.form.get("warmup", 1))
            arms = request.form.get("arms", "one")
            if arms not in ("one", "both"):
                raise ValueError("Invalid arms")
            device = parse_camera(request.form.get("camera", camera), request.form.get("camera_url", ""))
            resolution = request.form.get("resolution", "1280x720")
            chosen_model = request.form.get("model", model)
            if persistence not in (2, 3) or warmup not in (0, 1, 2) or resolution not in ("640x480", "1280x720", "1920x1080") or chosen_model not in ("lite", "full", "heavy"):
                raise ValueError("Invalid setting")
            width, height = map(int, resolution.split("x"))
        except ValueError:
            return jsonify(error="Invalid number.", code="bad_number"), 400
        if kind not in ("upload", "live", "demo"):
            return jsonify(error="Unknown mode.", code="bad_mode"), 400
        if kind == "upload":
            f = request.files.get("video")
            if f is None or not f.filename:
                return jsonify(error="Choose a video file first.", code="no_file"), 400
            ext = Path(f.filename).suffix.lower()
            if ext not in ALLOWED_VIDEO:
                return jsonify(error=f"Unsupported file type '{ext}'. Use: {', '.join(sorted(ALLOWED_VIDEO))}",
                               code="bad_type"), 400
            upload_dir.mkdir(parents=True, exist_ok=True)
            path = upload_dir / f"{uuid.uuid4().hex[:12]}{ext}"
            f.save(path)
            job = Job("upload", exercise, out_base_path, video_path=path, baseline=baseline, model=chosen_model, persistence=persistence,
                      original_name=Path(f.filename).name, warmup=warmup, arms=arms)
        elif kind == "live":
            if jobs.active_camera_job() is not None:
                return jsonify(error="The camera is already recording a set. Finish it first.",
                               code="camera_busy"), 409
            job = Job("live", exercise, out_base_path, camera=device, countdown=countdown, baseline=baseline,
                      model=chosen_model, persistence=persistence, resolution=(width,height), save_replay=request.form.get("save_replay") == "1",
                      preview=request.form.get("preview") == "1", warmup=warmup, arms=arms)
        elif kind == "demo":
            job = Job("demo", exercise, out_base_path, baseline=baseline, persistence=persistence, warmup=warmup, arms=arms)
        else:
            return jsonify(error="Unknown mode.", code="bad_mode"), 400
        try:
            job.group = profiles.allocate_set(request.form.get("profile_id", "guest"), request.form.get("workout_id") or None)
            if not jobs.reserve(job):
                return jsonify(error="The camera is already recording a set.", code="camera_busy"), 409
            try:
                job.start()
            except RuntimeError:
                jobs.remove(job.id)
                if job.video_path:
                    job.video_path.unlink(missing_ok=True)
                return jsonify(error="Could not start the analysis worker."), 503
        except ValueError as exc:
            if job.video_path:
                job.video_path.unlink(missing_ok=True)
            return jsonify(error=str(exc)), 400
        return jsonify(id=job.id, group=job.group)

    def _job(job_id: str) -> Job:
        job = jobs.get(job_id)
        if job is None:
            abort(404)
        return job

    @app.get("/api/status/<job_id>")
    def status(job_id):
        return jsonify(_job(job_id).status())

    @app.post("/api/stop/<job_id>")
    def stop(job_id):
        _job(job_id).stop()
        return jsonify(ok=True)

    @app.post("/api/release/<job_id>")
    def release(job_id):
        # Ends a live preview: "I'm ready". Countdown and recording consent may be set here.
        job = _job(job_id)
        try:
            raw = request.form.get("countdown")
            countdown = None if raw is None else float(raw)
            if countdown is not None:
                if not math.isfinite(countdown):   # check before clamping: min/max would hide NaN
                    raise ValueError
                countdown = max(0.0, min(15.0, countdown))
        except ValueError:
            return jsonify(error="Invalid number.", code="bad_number"), 400
        save = request.form.get("save_replay")
        if not job.release(countdown, None if save is None else save == "1"):
            return jsonify(error="This job is not waiting in preview.", code="not_preview"), 409
        return jsonify(ok=True)

    @app.get("/stream/<job_id>")
    def stream(job_id):
        job = _job(job_id)

        def gen():
            last = -1
            idle_since = time.monotonic()
            while True:
                n, jpeg = job.latest_jpeg()
                if jpeg is not None and n != last:
                    last = n
                    idle_since = time.monotonic()
                    yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                elif job.finished or time.monotonic() - idle_since > 30:
                    if jpeg is not None:
                        yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                    return
                time.sleep(0.03)

        return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame")

    @app.get("/results/<job_id>/<path:name>")
    def results(job_id, name):
        job = _job(job_id)
        folder = job.dir_for(job_id)
        if job.state != "done" or name not in ARCHIVE_FILES | {"trend.png", "angle_timeline.png"} or (folder / name).is_symlink():
            abort(404)
        return send_from_directory(folder, name)

    @app.get("/report/<job_id>")
    def report(job_id):
        name = "report_tr.html" if request.args.get("lang") == "tr" else "report.html"
        return redirect(f"/results/{job_id}/{name}")

    return app


def run(host: str = "127.0.0.1", port: int = 5000, open_browser: bool = True, **kw) -> None:
    app = create_app(**kw)
    url = f"http://{host}:{port}/"
    print(f"Technique consistency app running at {url}  (Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    app.run(host=host, port=port, threaded=True, debug=False, use_reloader=False)
