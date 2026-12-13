"""Command-line entry point.

    python -m formcheck app                               # browser interface: upload / live / demo
    python -m formcheck live  --exercise squat            # webcam
    python -m formcheck video --exercise curl --input set.mp4 --show
    python -m formcheck demo  --exercise squat --show     # no camera needed
"""

from __future__ import annotations

import argparse
import json
import datetime as dt
import sys
import time
from pathlib import Path

import cv2

from .exercises import get_exercise
from .session import Session
from . import __version__
from .timing import VideoClock, valid_fps


def _out_dir(base: str, exercise: str, source: str) -> Path:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    return Path(base) / f"{stamp}_{exercise}_{source}"


def _print_summary(analysis, paths) -> None:
    print("\n" + "=" * 70)
    print(f"Reps counted: {analysis.counted_reps}   |   movements left out: {analysis.left_out}")
    print(analysis.message)
    print("-" * 70)
    for v in analysis.verdicts:
        bits = [d.text() for d in v.deviations] + [f"check: {x}" for x in v.rule_failures]
        flag = "CHANGE" if v.confirmed_change else ("dev" if v.deviations else "")
        print(f"rep {v.number:>2}  {v.role:<9} {flag:<6} {'; '.join(bits)}")
    print("-" * 70)
    for k, p in paths.items():
        print(f"{k:>8}: {p}")
    print("=" * 70)


def _writer(path: Path, fps: float, size):
    return cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)


def run_capture(args, source_name: str) -> int:
    from .pose import PoseEstimator

    spec = get_exercise(args.exercise)
    is_cam = source_name == "live"
    cam = args.camera
    if is_cam and str(cam).isdigit():
        cam = int(cam)   # otherwise a phone camera stream address (v1.2)
    cap = cv2.VideoCapture(cam if is_cam else args.input)
    if not cap.isOpened():
        print(f"Could not open {'camera ' + str(args.camera) if is_cam else args.input}")
        cap.release()
        return 1
    if is_cam:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
    fps = valid_fps(cap.get(cv2.CAP_PROP_FPS))
    clock = VideoClock(fps)

    session = Session(spec, baseline_reps=args.baseline, side=args.side, warmup=args.warmup)
    out_dir = _out_dir(args.out, spec.name, source_name)
    out_dir.mkdir(parents=True, exist_ok=True)
    writer = None
    show = is_cam or args.show
    win = "Technique consistency - q: finish"
    last = None
    print(f"{spec.display_name}: {spec.setup_hint}")
    if is_cam:
        print("Press 'q' (or Esc) to finish the set and create the report.")

    from .performance import PerfMeter
    perf = PerfMeter(live=is_cam, model=args.model, max_gap_s=spec.thresholds.max_gap_s)
    visibility = None
    try:
        with PoseEstimator(model=args.model, model_path=args.model_path) as pose:
            t0 = time.monotonic()
            countdown = args.countdown if is_cam else 0
            idx = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                if is_cam:
                    t = time.monotonic() - t0
                else:
                    t = clock.update(cap.get(cv2.CAP_PROP_POS_MSEC))
                idx += 1
                it0 = time.perf_counter()
                lm = pose.process(frame, int(t * 1000))
                if is_cam and t < countdown:
                    draw = frame.copy()
                    cv2.putText(draw, f"Get ready: {countdown - t:.0f}", (30, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.4,
                                (255, 255, 255), 3, cv2.LINE_AA)
                    cv2.putText(draw, spec.setup_hint, (30, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                                (255, 255, 255), 2, cv2.LINE_AA)
                    from .draw import draw_skeleton
                    draw_skeleton(draw, lm, None)
                else:
                    for rep, ev in session.feed(t - countdown, lm, getattr(pose, "last_world", None)):
                        print(f"[{t:6.1f}s] {ev}")
                    draw = frame.copy()
                    session.render(draw, lm)
                last = draw
                perf.frame(time.monotonic(), time.perf_counter() - it0, None if (is_cam and t < countdown) else t)
                if is_cam and perf.frames % 60 == 0 and perf.status()["level"] != "ok":
                    print(f"Warning: only {perf.status()['fps']} frames/s processed; "
                          "try --model lite if reps are marked interrupted.")
                if args.save_video:
                    if writer is None:
                        writer = _writer(out_dir / "annotated.mp4", fps, (draw.shape[1], draw.shape[0]))
                    writer.write(draw)
                if show:
                    cv2.imshow(win, draw)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (ord("q"), 27):
                        break
            visibility = pose.visibility_stats.to_dict()
    finally:
        cap.release()
        if writer is not None:
            writer.release()
        if show:
            cv2.destroyAllWindows()
    if last is not None:
        cv2.imwrite(str(out_dir / "last_frame.png"), last)
    meta = {"source": source_name if is_cam else str(args.input), "exercise": spec.display_name,
            "fps": round(fps, 1), "mode": source_name, "model": args.model, "version": __version__,
            "video_timestamp_fallback_frames": clock.fallback_frames if not is_cam else None, "created": dt.datetime.now().isoformat(timespec="seconds"),
            "performance": perf.summary(), "visibility": visibility}
    analysis, paths = session.finish(out_dir, meta)
    _print_summary(analysis, paths)
    return 0


def run_demo(args) -> int:
    from .draw import blank_canvas
    from .synthetic import SyntheticConfig, generate

    spec = get_exercise(args.exercise)
    onset = None if args.no_change else args.onset
    cfg = SyntheticConfig(exercise=spec.name, n_reps=args.reps, onset_rep=onset,
                          partial_before_rep=args.partial_before, outlier_rep=args.outlier,
                          dropout_prob=args.dropout, seed=args.seed)
    frames, truth = generate(cfg)
    session = Session(spec, baseline_reps=args.baseline, warmup=args.warmup)
    out_dir = _out_dir(args.out, spec.name, "demo")
    out_dir.mkdir(parents=True, exist_ok=True)
    writer = None
    last = None
    delay = int(1000 / cfg.fps)
    for t, lm in frames:
        for rep, ev in session.feed(t, lm):
            print(f"[{t:6.1f}s] {ev}")
        if args.show or args.save_video:
            img = blank_canvas()
            cv2.putText(img, "SYNTHETIC TEST DATA", (14, img.shape[0] - 58), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                        (150, 150, 150), 1, cv2.LINE_AA)
            session.render(img, lm)
            last = img
            if args.save_video:
                if writer is None:
                    writer = _writer(out_dir / "annotated.mp4", cfg.fps, (img.shape[1], img.shape[0]))
                writer.write(img)
            if args.show:
                cv2.imshow("Synthetic demo - q: quit", img)
                if (cv2.waitKey(delay) & 0xFF) in (ord("q"), 27):
                    break
    if writer is not None:
        writer.release()
    if args.show:
        cv2.destroyAllWindows()
    if last is not None:
        cv2.imwrite(str(out_dir / "last_frame.png"), last)
    meta = {"source": "synthetic test data (no camera)", "mode": "demo", "model": "synthetic", "version": __version__, "exercise": spec.display_name,
            "injected_change_from_rep": onset, "seed": cfg.seed,
            "created": dt.datetime.now().isoformat(timespec="seconds")}
    analysis, paths = session.finish(out_dir, meta)
    _print_summary(analysis, paths)
    return 0


def run_experiment(args) -> int:
    from pathlib import Path as _P
    from .research import experiment as X
    from .research.labels import LabelError, export_csv, import_csv, load_labels, save_label
    d = _P(args.dir)
    try:
        if args.action == "init":
            X.init(d)
            print(f"Experiment folder ready: {d.resolve()}")
        elif args.action == "split":
            m = X.assign_split(d, args.test_share, args.seed)
            for part in ("calibration", "test"):
                print(f"{part:<12} {', '.join(sorted(p for p, s in m.items() if s == part))}")
        elif args.action == "run":
            done = X.run_system(d, model=args.model, force=args.force)
            print(f"Analysed {len(done)} video(s).")
        elif args.action == "evaluate":
            paths = X.evaluate(d, args.split)
            print(paths["markdown"].read_text(encoding="utf-8"))
        elif args.action == "compare":
            X.compare(d, args.split if args.split != "all" else "calibration")
            out = d / "reports" / f"methods_{args.split if args.split != 'all' else 'calibration'}" / "comparison.md"
            print(out.read_text(encoding="utf-8"))
        elif args.action == "select":
            data = X.select(d)
            print(f"Frozen configuration: {data['chosen']['key']} ({data['chosen']['method_name']})")
        elif args.action == "test":
            out = X.test(d)
            for name, paths in out.items():
                print(paths["markdown"].read_text(encoding="utf-8"))
        elif args.action == "export-labels":
            paths = export_csv(load_labels(d / "labels"), d / "reports" / "labels_csv")
            print(f"Written: {paths['sets']} and {paths['movements']}")
        elif args.action == "import-labels":
            if not args.sets_csv or not args.movements_csv:
                print("Give --sets-csv and --movements-csv")
                return 2
            labels = import_csv(_P(args.sets_csv), _P(args.movements_csv))
            for lab in labels:
                save_label(d / "labels", lab)
            print(f"Imported {len(labels)} label(s).")
    except (X.ExperimentError, LabelError) as exc:
        print(f"Error: {exc}")
        return 1
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="formcheck", description="Personalized exercise technique consistency analysis")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--exercise", "-e", default="squat", help="squat | curl")
        sp.add_argument("--baseline", type=int, default=3, help="number of early reps used as personal reference")
        sp.add_argument("--warmup", type=int, default=1, choices=[0, 1, 2],
                        help="first usable reps treated as warm-up (not part of the reference); v0.9.1 behaviour = 0")
        sp.add_argument("--out", default="results", help="output folder")
        sp.add_argument("--save-video", action="store_true", help="also save an annotated video")

    def capture(sp):
        sp.add_argument("--model", default="full", choices=["lite", "full", "heavy"])
        sp.add_argument("--model-path", default=None, help="use a local .task model file")
        sp.add_argument("--side", default=None, choices=["left", "right"], help="force body side")

    lv = sub.add_parser("live", help="analyse a set from the webcam")
    common(lv)
    capture(lv)
    lv.add_argument("--camera", default=0)
    lv.add_argument("--width", type=int, default=1280)
    lv.add_argument("--height", type=int, default=720)
    lv.add_argument("--countdown", type=float, default=5.0, help="seconds to get into position")

    vd = sub.add_parser("video", help="analyse a recorded video")
    common(vd)
    capture(vd)
    vd.add_argument("--input", "-i", required=True)
    vd.add_argument("--show", action="store_true")

    dm = sub.add_parser("demo", help="run on synthetic test data (no camera)")
    common(dm)
    dm.add_argument("--show", action="store_true")
    dm.add_argument("--reps", type=int, default=12)
    dm.add_argument("--onset", type=int, default=8, help="rep where the injected change starts")
    dm.add_argument("--no-change", action="store_true")
    dm.add_argument("--partial-before", type=int, default=None)
    dm.add_argument("--outlier", type=int, default=None)
    dm.add_argument("--dropout", type=float, default=0.0)
    dm.add_argument("--seed", type=int, default=7)

    ap = sub.add_parser("app", help="open the browser interface (upload a video or use the webcam)")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--model", default="full", choices=["lite", "full", "heavy"])
    ap.add_argument("--out", default="results")
    ap.add_argument("--no-browser", action="store_true")

    bt = sub.add_parser("batch", help="analyse every video in a folder (e.g. a public dataset); results appear in the app")
    bt.add_argument("--input-dir", required=True)
    bt.add_argument("--exercise", "-e", default="auto", help="squat | curl | auto")
    bt.add_argument("--out", default="results")
    bt.add_argument("--model", default="full", choices=["lite", "full", "heavy"])
    bt.add_argument("--baseline", type=int, default=3)
    bt.add_argument("--warmup", type=int, default=1, choices=[0, 1, 2])

    cb = sub.add_parser("calibrate", help="research: suggest check thresholds from labelled sets (good/bad)")
    cb.add_argument("--results", default="results"); cb.add_argument("--labels", required=True)
    cb.add_argument("--exercise", "-e", required=True, choices=["squat", "curl", "pushup"])
    cb.add_argument("--out", default="models", help="where reports (and with --apply the thresholds) are written")
    cb.add_argument("--apply", action="store_true", help="write the stable suggestions; the app uses them from its next start")

    mlp = sub.add_parser("ml", help="research: experimental good/bad form classifier from labelled videos")
    mls = mlp.add_subparsers(dest="ml_cmd", required=True)
    m1 = mls.add_parser("labels", help="write labels.csv with guessed good/bad labels and subject ids (review it!)")
    m1.add_argument("--results", default="results"); m1.add_argument("--out", default="labels.csv")
    m1.add_argument("--exercise", "-e", default=None, choices=["squat", "curl", "pushup"])
    m2 = mls.add_parser("train", help="train and cross-validate the classifier")
    m2.add_argument("--results", default="results"); m2.add_argument("--labels", required=True)
    m2.add_argument("--exercise", "-e", required=True, choices=["squat", "curl", "pushup"]); m2.add_argument("--model-out", default=None)
    m3 = mls.add_parser("predict", help="predict good/bad for one session folder")
    m3.add_argument("--model", required=True); m3.add_argument("--session", required=True)

    lb = sub.add_parser("lab", help="research: blind annotation tool for an experiment folder")
    lb.add_argument("--dir", required=True, help="experiment folder (created if missing)")
    lb.add_argument("--port", type=int, default=5001)
    lb.add_argument("--no-browser", action="store_true")

    ex = sub.add_parser("experiment", help="research: split, run, evaluate and compare methods")
    ex.add_argument("action", choices=["init", "split", "run", "evaluate", "compare", "select", "test",
                                       "export-labels", "import-labels"])
    ex.add_argument("dir", help="experiment folder")
    ex.add_argument("--split", default="all", choices=["all", "calibration", "test"],
                    help="which labelled sets to use (evaluate / compare)")
    ex.add_argument("--test-share", type=float, default=0.4, help="share of participants in the test split")
    ex.add_argument("--seed", type=int, default=2026, help="random seed for the participant split")
    ex.add_argument("--model", default="full", choices=["lite", "full", "heavy"])
    ex.add_argument("--force", action="store_true", help="re-run analyses that already have results")
    ex.add_argument("--sets-csv", default=None)
    ex.add_argument("--movements-csv", default=None)

    dr = sub.add_parser("doctor", help="check Python, packages, pose model, camera and video codecs")
    dr.add_argument("--camera", type=int, default=0)
    dr.add_argument("--skip-camera", action="store_true")
    dr.add_argument("--model", default="full", choices=["lite", "full", "heavy"])
    dr.add_argument("--no-download", action="store_true", help="only check whether the model file exists")

    args = p.parse_args(argv)
    if args.cmd == "calibrate":
        from .research.calibrate import format_report, run as run_calibration
        r = run_calibration(Path(args.results), Path(args.labels), args.exercise, Path(args.out), apply=args.apply)
        print(format_report(r))
        if args.apply:
            print(f"Applied: {r.get('applied') or 'nothing (no stable suggestion)'} -> {args.out}/calibration_{args.exercise}.json")
        return 0
    if args.cmd in ("live", "video", "demo", "batch"):
        from .exercises import apply_calibration
        from .pose import DEFAULT_MODEL_DIR
        apply_calibration(DEFAULT_MODEL_DIR)
    if args.cmd == "batch":
        from .research.runner import batch
        done, failed = batch(Path(args.input_dir), args.exercise, Path(args.out), model=args.model,
                             baseline=args.baseline, warmup=args.warmup)
        print(f"{len(done)} analysed, {len(failed)} failed. Open the app (Progress / Research) to see them.")
        return 0 if done or not failed else 1
    if args.cmd == "ml":
        from .research import ml
        if args.ml_cmd == "labels":
            n = ml.write_label_template(Path(args.results), Path(args.out), args.exercise)
            print(f"{n} sessions written to {args.out}. Check every label and subject before training.")
            return 0
        if args.ml_cmd == "train":
            out = Path(args.model_out or f"models/ml_{args.exercise}.json")
            report = ml.train(Path(args.results), Path(args.labels), args.exercise, out)
            print(ml.format_report(report) + f"Model: {out}")
            return 0
        res = ml.predict(Path(args.model), Path(args.session))
        print(json.dumps(res, indent=2) if res else "Too few counted repetitions for a prediction.")
        return 0
    if args.cmd == "lab":
        from .research.labapp import run_lab
        run_lab(args.dir, port=args.port, open_browser=not args.no_browser)
        return 0
    if args.cmd == "experiment":
        return run_experiment(args)
    if args.cmd == "doctor":
        from .doctor import run_doctor
        return run_doctor(camera=args.camera, skip_camera=args.skip_camera, model=args.model,
                          download=not args.no_download)
    if args.cmd == "app":
        from .webapp import run
        run(port=args.port, open_browser=not args.no_browser, out_base=args.out, model=args.model,
            camera=args.camera)
        return 0
    if args.cmd == "demo":
        return run_demo(args)
    return run_capture(args, "live" if args.cmd == "live" else "video")


if __name__ == "__main__":
    sys.exit(main())
