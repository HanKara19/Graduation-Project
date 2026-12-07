# FormCheck — Personalized Exercise Technique Consistency Analysis

Interface 1.1 on the v0.9.1 analysis engine. See [RELEASE_FORMCHECK_1_1.md](RELEASE_FORMCHECK_1_1.md) for this revision. What changed: [RELEASE_FORMCHECK_1_0.md](RELEASE_FORMCHECK_1_0.md).

İstanbul Nişantaşı University · Software Engineering · ESOF433 · Group 10
Ömer Faruk Önal · Cengizhan Karakaş · Ceren Çakıroğlu — Advisor: Dr. Sibel Boran

A camera-based prototype for **bodyweight squats** and **biceps curls**. It
counts repetitions, builds a **personal baseline** from the first clear
repetitions and reports **at which movement the technique first changes and
stays changed**, and which measurement changed. Basic technique checks are
reported separately, because a consistent movement is not necessarily a
correct one.

> Educational prototype. Values are 2-D estimates from one camera. It does not
> diagnose fatigue, pain or injury risk and is not medical advice. All
> thresholds are initial values; they have **not** yet been calibrated on
> recordings of real people.

```
camera / video ─► MediaPipe Pose ─► joint angles ─► movement segmentation
                                                     │
      reports (HTML, PDF, CSV, JSON, PNG) ◄─ personal baseline + rules + change decision
```

What changed in this version: [RELEASE_V09.md](RELEASE_V09.md).
How to run the evaluation with participants: [EXPERIMENT_PROTOCOL.md](EXPERIMENT_PROTOCOL.md).

---

## 1. Requirements

| | |
|---|---|
| Python | 3.11 or 3.12 recommended (3.10 and 3.13 may work). MediaPipe may not install on other versions. |
| OS | Windows 10/11, macOS or Linux, 64-bit |
| Hardware | Webcam (built-in or USB) for live use; ~2 GB free disk for packages |
| Internet | Only for installation and the first run (pose model download, ~9 MB) |
| Browser | Chrome, Edge or Firefox (current version) |

`requirements.txt` lists minimum versions. `requirements-lock.txt` lists the
exact versions the v0.9 tests were run with (Linux, Python 3.13 — see §9).

## 2. Installation

### Windows (scripts)

1. Install Python 3.12 from python.org and tick **"Add python.exe to PATH"**.
2. Double-click **`install_windows.bat`** — creates `.venv`, installs the
   packages, downloads the pose model and runs a system check.
3. Double-click **`check_system.bat`** to test the webcam (enter the camera
   number, usually 0).
4. Double-click **`start_windows.bat`** — the app opens at
   `http://127.0.0.1:5000`. Close the window to stop it.

### Any OS (manual)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m formcheck doctor            # checks everything, downloads the model
python -m formcheck app
```

### System check (`python -m formcheck doctor`)

Checks Python version, every package, the pose model file (downloads it unless
`--no-download`), MediaPipe model loading, OpenCV video writing (codecs), Flask
and the webcam (`--camera 1` for another camera, `--skip-camera` to skip).
Every failed check prints what to do next. Common problems:

| Message | What to do |
|---|---|
| `mediapipe` not installed / fails to import | Use Python 3.11 or 3.12; reinstall with `install_windows.bat` |
| Model file missing, no internet | Download the URL printed by `doctor` into `models/` |
| Camera cannot be opened | Close other apps using it (Teams, Zoom, browser tabs), try `--camera 1`, check Windows privacy settings → Camera |
| Port 5000 in use | `python -m formcheck app --port 5050` |

## 3. Using the app (`python -m formcheck app`)

The app opens in **English and Light Mode**. The header has Home, Workout,
Progress and Research, a language menu (English, Türkçe, Deutsch, Español,
Français, Italiano, Português, Polski), a sun/moon switch and **Appearance**
(Light / Dark / System, six accent colours, reduce motion). Choices are saved
in the browser.

1. **Home:** choose squat or biceps curl, then *Live Camera*, *Upload Video* or
   *Demo Mode*. Profiles, workout groups, baseline size, confirmation length,
   pose model, camera index and resolution are under *Advanced settings*.
2. **Get Ready (live):** camera placement guide, countdown, optional voice coach
   and optional local recording (off by default — only with the person's
   consent). Press *I'm ready*: the checks then come from the live camera
   (camera connected, pose model loaded, required joints visible, starting
   position, steady tracking). Side view is advice only; it is not measured.
3. **Train:** large video, rep counter, starting-form status and personal range,
   one coach sentence and a symbol per movement (B starting form, ✓ consistent,
   ~ possible change, ! confirmed change, — not counted). *Finish set* ends it.
4. **Results:** starting form vs. compared reps, a clickable rep strip, the
   observed pose of any rep next to (or over) the starting form, replay when
   available, the verdict, technique checks, report/PDF/CSV and *Detailed
   analysis*.
5. **Progress:** real workouts and demo sets kept apart, statistics,
   achievements (real sets only), comparison of two sessions, delete.
6. **Research:** detailed analysis and exports for any saved session.

If the camera cannot be opened, the page says so, shows what was checked and
offers Retry with another camera index, Upload Video or the demo.

### How results are expressed

* **Counts, not percentages.** "Consistent movements 6/9 · Deviating 3 ·
  Uncertain 0 · Not counted 1". The four groups cover the movements after the
  baseline and do not overlap. These counts compare a person with their own
  baseline; they do not measure correct technique or safety.
* **Rep number vs. movement number.** Every detected movement gets a movement
  number (1, 2, 3 … including movements that were not counted). Only complete
  movements get a rep number. Text shows the rep number and adds the movement
  number only when they differ: `rep 10 (movement 11)`, `movement 6 (not
  counted)`. The same rule is used in live messages, the video overlay,
  dashboard, charts, timeline, HTML, PDF, CSV and JSON.
* **First change** = first movement of a persistent deviation; **confirmed at**
  = the movement where persistence was reached. A single odd movement is not a
  change.
* **No decision** ("insufficient or uncertain data") is shown when tracking
  was too poor to say that nothing changed. It is never reported as "no
  change".

### Command line

```bash
python -m formcheck live  -e squat              # webcam, press q to finish
python -m formcheck video -e curl -i set.mp4 --show --save-video
python -m formcheck demo  -e squat --show        # synthetic, no camera
python -m formcheck demo  -e curl --partial-before 6 --dropout 0.02
```

Options: `--model lite|full|heavy`, `--baseline 3|5`, `--camera N`.

## 4. Output files (`results/<date>_<exercise>_<source>/`)

| file | content |
|---|---|
| `report.html`, `report_tr.html` | summary, charts, per-movement table |
| `report.pdf`, `report_tr.pdf` | printable report |
| `reps.csv` | one row per movement (`attempt_id` = movement number, `number` = rep number, status, metrics) |
| `frames.csv` | per-frame angles and tracking validity |
| `details.json`, `summary.json` | machine-readable result incl. processing performance and visibility diagnostics |
| `records.json` | exact per-movement measurements, used for offline method comparison |
| `trend*.png`, `angle_timeline*.png` | charts |
| `annotated.mp4` | with `--save-video` |

## 5. Recording setup

* **Side view**, camera at about hip height, 2–3 m away, whole body in frame.
* Even lighting, no window behind the person, plain background, one person.
* Curl: working arm towards the camera.
* Fixed camera (tripod or stand), 30 fps or more.

## 6. How it works

| step | module | what it does |
|---|---|---|
| pose | `pose.py` | MediaPipe Pose Landmarker (VIDEO mode), image landmarks in pixels + visibility. Visibility is a probability for this model (see RELEASE_V09 §1); NaN/inf/out-of-range values count as "not visible" and are reported |
| features | `geometry.py`, `exercises.py` | knee/hip/elbow angles, trunk lean, upper-arm drift; NaN instead of a crash when a point is missing |
| side lock | `exercises.choose_side` | follows the most visible body side for the whole set |
| movements | `reps.py` | hysteresis state machine on the main angle; incomplete, interrupted, too fast or too slow movements are kept with a reason, not counted; 101-point normalised movement curve |
| baseline | `analysis.py`, `insights.py` | median of the first 3 (or 5) usable reps; tolerance = max(3 × 1.4826 × MAD, minimum, relative); unstable baselines are rejected |
| change | `analysis.py` | a movement deviates when a metric passes the tolerance in the "worse" direction or its curve RMSE exceeds the curve limit; a change is **confirmed** when the same metric deviates on 2 consecutive movements |
| rules | `exercises.py` | squat: depth ≤ 110°, trunk lean ≤ 50°, full stand ≥ 160°; curl: peak flexion ≤ 60°, extension ≥ 150°, elbow drift ≤ 30°, trunk swing ≤ 15° |
| speed | `performance.py` | processed FPS, frame time, analysis gaps; "slow" below 8 FPS, "too slow" below 2 frames per tracking-gap limit (0.7 s → 2.9 FPS) |
| reports | `report.py`, `pdf_report.py` | HTML / PDF / CSV / JSON / PNG |

## 7. Research tools (for the evaluation, separate from the user app)

| command | purpose |
|---|---|
| `python -m formcheck lab --dir experiment` (Windows: `start_annotation_tool.bat`) | blind manual labelling of videos in `experiment/videos/`: movement start/end, partial movements, tracking interruptions, observed onset, changed metric, isolated deviations, uncertain, notes. Never shows system results. Opens at port 5001 |
| `python -m formcheck experiment init experiment` | create the folder structure |
| `… experiment split experiment --test-share 0.4 --seed 2026` | calibration/test split **per participant** (no leakage) |
| `… experiment run experiment` | analyse every labelled video |
| `… experiment evaluate experiment --split calibration` | count MAE, exact count accuracy, missed/extra, precision/recall/F1 of the set-level change decision, false alarm rate, onset MAE and ±1 accuracy, confirmation latency, valid frame ratio, analysis coverage, processed FPS, processing time — squat, curl and combined; table, CSV, JSON, charts |
| `… experiment compare experiment --split calibration` | methods M1–M5 × baseline 3/5 × persistence 1/2/3 on the same saved measurements |
| `… experiment select experiment` | choose and freeze one configuration using calibration data only |
| `… experiment test experiment` | evaluate the frozen configuration on the test split (once) |
| `… experiment export-labels / import-labels experiment` | labels as `sets.csv` + `movements.csv` |

Rules built into the tools: an uncertain or undecided set is never counted as
a correct "no change"; a metric with no data is reported as N/A, never 0;
thresholds are not optimised, only predefined settings are compared. Full
procedure, scenarios S1–S12 and reporting rules: `EXPERIMENT_PROTOCOL.md`.

## 8. Tests

```bash
python -m pytest -q          # unit, analysis, web and UI-asset tests; no camera or pose model needed
python tools/browser_e2e.py  # 13 browser flows on the real app with a simulated camera (Playwright + Chromium)
python tools/benchmark.py    # 180 generated sets → benchmark_v09.txt
```

The tests cover the app flows (upload, live with early finish, demo, missing
camera, wrong file type), angle maths, missing data, counting, partial
movements, tracking loss, numbering across all outputs, visibility handling,
FPS reporting, the research metrics with known-answer data, the labelling
tool, the participant split and the offline replay. Generated (synthetic)
sets test the **logic**; they say nothing about accuracy on real people.

## 9. What has and has not been verified

Verified in v0.9 (Linux, Python 3.13, exact versions in `requirements-lock.txt`):
automated tests, benchmark, Flask app in Chromium (upload/live flows with a
simulated camera and simulated pose output, TR/EN, light/dark), HTML and PDF
reports, the labelling tool in a browser, synthetic demos of both exercises.

**Not verified:** a real webcam, real MediaPipe inference on a real person
(the model file could not be downloaded in the build environment), Windows
and the `.bat` scripts, Python 3.11/3.12, macOS, and any accuracy on real
people. These need the steps in `MANUAL_TEST_V07.md` and the experiment
protocol on the target computer.

## 10. Türkçe hızlı başlangıç

1. Python 3.12 kur ("Add python.exe to PATH" işaretli).
2. Windows: `install_windows.bat` → `check_system.bat` (kamera testi) →
   `start_windows.bat`. Diğer sistemler: §2'deki komutlar.
3. Uygulama İngilizce ve açık modda açılır. Sağ üstteki dil menüsünden **Türkçe**'yi
   seç (tercih saklanır). Egzersizi seç, sonra **Canlı Kamera**, **Video Yükle** veya
   **Demo Modu** ile başla. Görünüm menüsünden koyu mod ve 6 vurgu rengi seçilebilir.
4. Kameraya **yandan** dur, tüm vücut görünsün. Hazırlık ekranındaki kontroller canlı
   kameradan gelir; yan duruş ölçülmez, yalnızca önerilir. İşlem yavaşsa uygulama
   bunu gösterir ve **Lite** modeli önerir. Kamera açılmazsa kamera numarası seçip
   tekrar deneyebilir, video yükleyebilir veya demoyu açabilirsin.
5. Sonuçlar yüzde olarak değil sayı olarak verilir: "Tutarlı hareketler 6/9".
   "10. tekrar (11. hareket)" ifadesi, arada sayılmayan bir hareket olduğunu
   gösterir.
6. Deney için: `start_annotation_tool.bat` (etiketleme aracı) ve
   `EXPERIMENT_PROTOCOL.md`.
7. Gerçek kamera, gerçek MediaPipe çıkarımı ve Windows bu sürümde test
   edilmedi; sentetik test sonuçları gerçek insan performansı değildir.

## Version history

`RELEASE_V02.md` … `RELEASE_V09.md` describe each version. Older benchmark
files (`benchmark_v02.txt`, `benchmark_v07.txt`) are historical results.

## v0.9.1 research validity fixes

See `RELEASE_V091.md` and the updated `EXPERIMENT_PROTOCOL.md`. Use new v0.9.1 result records for experiments. Method comparison is calibration-only, and independent tests must use the frozen workflow. Overall and selective metrics are distinct. No real-human or camera validation is implied by the synthetic tests.
