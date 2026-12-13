"""Evaluate FormCheck on labelled real videos (e.g. the Mendeley exercise-quality dataset).

    python tools/real_data_eval.py --videos mendeley --cache .pose_cache
    python tools/real_data_eval.py --videos mendeley --cache .pose_cache --code ../FormCheck-1.4

Step 1 runs the pose model once per video and caches the landmarks (about 20 s per video on
a laptop CPU). Step 2 replays the cached frames through the app's tracker and analysis
(seconds for 120 videos), so a code change can be measured on all videos at once.
``--code`` replays with another FormCheck folder (before/after comparisons).

File names must contain the exercise and the label, as in the dataset:
``subject_011_squat_good_side.mp4``, ``subject_011_bicep_curl_bad_side.mp4``,
``subject_011_push_up_good_side.mp4``.
"""
from __future__ import annotations

import argparse
import collections
import pickle
import sys
from pathlib import Path

VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}


def exercise_of(stem: str):
    s = stem.lower()
    if "squat" in s:
        return "squat"
    if "curl" in s or "bicep" in s:
        return "curl"
    if "push" in s:
        return "pushup"
    return None


def label_of(stem: str):
    s = stem.lower()
    return "good" if "_good" in s else "bad" if "_bad" in s else None


def extract(videos, cache: Path):
    import cv2
    from formcheck.pose import PoseEstimator
    from formcheck.timing import VideoClock, valid_fps
    cache.mkdir(parents=True, exist_ok=True)
    for v in videos:
        dst = cache / (v.stem + ".pkl")
        if dst.exists():
            continue
        cap = cv2.VideoCapture(str(v))
        clock = VideoClock(valid_fps(cap.get(cv2.CAP_PROP_FPS)))
        pose, frames = PoseEstimator(model="full"), []
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t = clock.update(cap.get(cv2.CAP_PROP_POS_MSEC))
            lm = pose.process(frame, int(t * 1000))
            frames.append((t, lm, pose.last_world, pose.people))
        cap.release()
        pickle.dump({"frames": frames}, dst.open("wb"))
        print(f"cached {v.name}: {len(frames)} frames", flush=True)


def find_duplicates(videos, cache: Path):
    """Identical files (same bytes). Real finding in the Mendeley download: some videos appear twice,
    sometimes once as good and once as bad. Conflicting copies are all skipped, same-label copies
    are kept once. Written to cache/duplicates.json so later replays without --videos use it too."""
    import hashlib, json
    by_hash = collections.defaultdict(list)
    for v in videos:
        by_hash[hashlib.md5(v.read_bytes()).hexdigest()].append(v.stem)
    skip, groups = [], []
    for stems in by_hash.values():
        if len(stems) < 2:
            continue
        stems = sorted(stems)
        groups.append(stems)
        labels = {(exercise_of(x), label_of(x)) for x in stems}
        skip += stems if len(labels) > 1 else stems[1:]
    (cache / "duplicates.json").write_text(json.dumps({"groups": groups, "skip": skip}, indent=1))
    return groups, set(skip)


def load_skip(cache: Path):
    import json
    f = cache / "duplicates.json"
    return set(json.loads(f.read_text())["skip"]) if f.exists() else set()


def replay(path: Path, warmup: int = 1):
    from formcheck.analysis import analyze_session
    from formcheck.exercises import get_exercise
    from formcheck.session import Session
    spec = get_exercise(exercise_of(path.stem))
    s = Session(spec, baseline_reps=3, persistence=2, warmup=warmup)
    for t, lm, world, _people in pickle.load(path.open("rb"))["frames"]:
        s.feed(t, lm, world)
    s.tracker.finish()
    return spec, s.tracker, analyze_session(spec, s.tracker.reps, 3, 2, warmup=warmup)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--videos", type=Path, help="folder with the labelled videos (searched recursively)")
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--code", type=Path, help="FormCheck folder to replay with (default: this one)")
    ap.add_argument("--details", action="store_true", help="one line per video")
    a = ap.parse_args(argv)
    root = (a.code or Path(__file__).resolve().parents[1]).resolve()
    sys.path.insert(0, str(root))
    if a.videos:
        vids = sorted(p for p in a.videos.rglob("*") if p.suffix.lower() in VIDEO_EXT and exercise_of(p.stem))
        extract(vids, a.cache)
        groups, _ = find_duplicates(vids, a.cache)
        for g in groups:
            print("identical files:", ", ".join(g))
    skip = load_skip(a.cache)
    if skip:
        print(f"skipped {len(skip)} duplicate videos (see {a.cache / 'duplicates.json'})")
    agg = collections.defaultdict(collections.Counter)
    for p in sorted(a.cache.glob("*.pkl")):
        ex, label = exercise_of(p.stem), label_of(p.stem)
        if not ex or not label or p.stem in skip:
            continue
        spec, tr, res = replay(p)
        k = agg[(ex, label)]
        k["videos"] += 1
        k["counted reps"] += res.counted_reps
        k["starting form found"] += int(bool(res.baseline_reps))
        k["frames usable"] += tr.frames_valid
        k["frames"] += tr.frames_total
        for rule, reps in res.rule_summary.items():
            k["rule " + rule] += len(reps)
        if a.details:
            print(ex, p.stem, res.counted_reps, res.status, {r: len(v) for r, v in res.rule_summary.items()}, sep=" | ")
    print(f"FormCheck code: {root}")
    for (ex, label), k in sorted(agg.items()):
        rules = ", ".join(f"{r[5:]} {n}/{k['counted reps']}" for r, n in sorted(k.items()) if r.startswith("rule "))
        print(f"{ex:7s} {label:4s} videos {k['videos']:2d} | counted reps {k['counted reps']:4d} | usable frames "
              f"{100 * k['frames usable'] // max(1, k['frames']):3d}% | starting form found {k['starting form found']:2d}"
              f" | failed checks: {rules or '-'}")


if __name__ == "__main__":
    main()
