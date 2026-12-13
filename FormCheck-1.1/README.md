# FormCheck — Personalized Exercise Technique Consistency Analysis

Interface 1.4 on the v0.9.2 analysis engine. What changed: [RELEASE_FORMCHECK_1_4.md](RELEASE_FORMCHECK_1_4.md),
[1.3](RELEASE_FORMCHECK_1_3.md), [1.2](RELEASE_FORMCHECK_1_2.md) (and [1.1](RELEASE_FORMCHECK_1_1.md), [1.0](RELEASE_FORMCHECK_1_0.md)). Why things work the way they do: [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md).

İstanbul Nişantaşı University · Software Engineering · ESOF433 · Group 10
Ömer Faruk Önal · Cengizhan Karakaş · Ceren Çakıroğlu — Advisor: Dr. Sibel Boran

A camera-based prototype for **bodyweight squats**, **biceps curls** and (since 1.4) **push-ups**. It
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

1. **Home:** choose squat, biceps curl (one arm, or both arms alternating –
   experimental), push-up or *Automatic* (uploads and demo: squat or curl is recognised),
   then *Live Camera*, *Upload Video* or *Demo Mode*. *Correct form guide* shows
   the movement, a typical mistake and the checks. Profiles, workout groups,
   warm-up reps, baseline size, confirmation length, pose model, camera index,
   a phone camera address and resolution are under *Advanced settings*.
2. **Get Ready (live):** the camera opens straight away as a **preview**: you
   see yourself and the checks come from the live camera (camera connected,
   pose model loaded, required joints visible, starting position, steady
   tracking) while you take your place. Nothing is analysed yet. Countdown,
   voice coach and the optional local recording (off by default — only with
   the person's consent) can still be changed. *I'm ready* starts the
   countdown; *Stop* closes the camera and saves nothing. An unused preview
   closes after 10 minutes. The checks name missing joints and estimate the
   side view, check the lighting (too dark / back light) and whether anyone else is in
   the picture; the first press of *I'm ready* only warns while a check is not green.
3. **Train:** large video, rep counter, starting-form status, a gauge with your
   starting-form range and where the **last counted rep's deepest point**
   landed, the live technique-check tally, one coach sentence and a symbol per
   movement (W warm-up, B starting form, ✓ consistent, ~ possible change,
   ! confirmed change, — not counted). *Finish set* ends it.
4. **Results:** starting form vs. compared reps, a clickable rep strip, the
   observed pose of any rep next to (or over) the starting form, replay when
   available, the verdict, technique checks, the tempo of the selected rep,
   a comparison with the same profile's previous set and with a chosen reference
   set, a rest timer with *Start next set* (live), report/PDF/CSV and *Detailed analysis*.
   The video shows the measured angle as an arc.
5. **Progress:** real workouts and demo sets kept apart, statistics,
   achievements (real sets only), comparison of two sessions, the change across
   the sets of a workout with a *Workout report (PDF)*, *Download all sessions (CSV)*, delete.
6. **Research:** detailed analysis and exports for any saved session, with an
   *On this page* bar to jump between sections.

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
| baseline | `analysis.py`, `insights.py` | median of the first 3 (or 5) usable reps after the warm-up rep(s); tolerance = max(3 × 1.4826 × MAD, minimum, relative); baselines whose angle metrics vary too much are rejected (repetition time is informative only since 0.9.2) |
| change | `analysis.py` | a movement deviates when a metric passes the tolerance in the "worse" direction or its curve RMSE exceeds the curve limit; a change is **confirmed** when the same metric deviates on 2 consecutive movements |
| rules | `exercises.py` | squat: depth ≤ 110°, trunk lean ≤ 50°, full stand ≥ 160°; curl: peak flexion ≤ 60°, extension ≥ 150°, elbow drift ≤ 30°, trunk swing ≤ 15°; push-up: depth ≤ 100°, lockout ≥ 155°, body line bend ≤ 20° (built-in values; `formcheck calibrate --apply` can replace them) |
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
| `python -m formcheck batch --input-dir videos -e auto` | analyse every video in a folder (e.g. a public dataset); each becomes a normal session |
| `python -m formcheck calibrate --labels labels.csv -e squat [--apply]` | data-based check thresholds from labelled sets (balanced accuracy, leave-one-subject-out); `--apply` makes the app use the stable suggestions |
| `python -m formcheck ml labels / train / predict` | experimental good/bad form classifier from labelled videos (leave-one-subject-out evaluation); shown on the Research page when a model exists |

Public dataset with good/bad labels (CC BY 4.0, 26 subjects, side/front/diagonal phone
videos incl. bodyweight squat and alternating dumbbell curl):
https://data.mendeley.com/datasets/kgbb3yn47p/3 — steps in `RELEASE_FORMCHECK_1_2.md`.

Rules built into the tools: an uncertain or undecided set is never counted as
a correct "no change"; a metric with no data is reported as N/A, never 0;
thresholds are not optimised, only predefined settings are compared. Full
procedure, scenarios S1–S12 and reporting rules: `EXPERIMENT_PROTOCOL.md`.

## 8. Tests

```bash
python -m pytest -q          # unit, analysis, web and UI-asset tests; no camera or pose model needed
                             # (includes the browser-logic unit tests in tests/js when Node.js is installed)
node --test tests/js/*.test.mjs   # the same browser-logic unit tests on their own
python tools/browser_e2e.py  # 17 browser flows on the real app with a simulated camera (Playwright + Chromium),
                             # including an automated accessibility audit
python tools/benchmark.py    # 180 generated sets (v0.9.1 settings; identical to benchmark_v091.txt)
python tools/benchmark.py 30 --warmup 1   # app default since 0.9.2 → benchmark_v092_warmup1.txt
python tools/translation_review.py  # regenerate TRANSLATION_REVIEW.md / .csv for native-speaker review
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

In 1.2–1.4 additionally: 199 automated tests, 17 browser flows, the benchmark
(identical to v0.9.1 without warm-up) and the pose model loading and running
on a frame. The first real webcam sessions (7 Dec 2026, in `results/`) showed
the two problems fixed in 0.9.2 (see `RELEASE_FORMCHECK_1_2.md`).

In 1.5: 120 real side-view gym videos (Mendeley exercise-quality dataset, squat / curl /
push-up, good and bad) were analysed with the real pose model. This led to three tracking
fixes and a reproducible evaluation tool: see `REAL_DATA_EVALUATION.md`
(`python tools/real_data_eval.py --videos <folder> --cache .pose_cache`).

**Not verified:** real MediaPipe inference on a recording of a person in this
build environment, accuracy on real people, Windows
and the `.bat` scripts, Python 3.11/3.12, macOS, and any accuracy on real
people. These need the steps in `MANUAL_TEST_V07.md` and the experiment
protocol on the target computer.

## 10. Türkçe hızlı başlangıç

1. Python 3.12 kur ("Add python.exe to PATH" işaretli).
2. Windows: `install_windows.bat` → `check_system.bat` (kamera testi) →
   `start_windows.bat`. Diğer sistemler: §2'deki komutlar.
3. Uygulama İngilizce ve açık modda açılır. Sağ üstteki dil menüsünden **Türkçe**'yi
   seç (tercih saklanır). Egzersizi seç (squat, biceps curl ya da yüklenen video için
   **Otomatik**), sonra **Canlı Kamera**, **Video Yükle** veya **Demo Modu** ile başla.
   **Doğru form rehberi** hareketi, sık yapılan hatayı ve kontrolleri gösterir.
   Görünüm menüsünden koyu mod ve 6 vurgu rengi seçilebilir.
4. Kameraya **yandan** dur, tüm vücut görünsün. Canlı Kamera seçilince kamera hemen
   **önizleme** olarak açılır: kendini görür, yerini alırken kontrolleri canlı izlersin;
   bu sırada hiçbir şey analiz edilmez. Kontroller görünmeyen eklemi adıyla söyler
   ("Görünmüyor: ayak bileği") ve yandan duruşu tahmin eder. Bir kontrol yeşil değilken
   **Hazırım**'a ilk basış yalnızca uyarır; ikinci basış (**Yine de başla**) geri sayımı
   başlatır. **Durdur** kamerayı kapatır ve hiçbir şey kaydetmez. İşlem yavaşsa uygulama
   bunu gösterir ve **Lite** modeli önerir. Kamera açılmazsa kamera numarası seçip
   tekrar deneyebilir, video yükleyebilir veya demoyu açabilirsin.
5. Setin ilk tekrarı **ısınma** tekrarıdır (W); başlangıç formu sonraki 3 tekrardan
   oluşur (Gelişmiş ayarlardan 0–2). Sonuçlar yüzde olarak değil sayı olarak verilir:
   "Tutarlı hareketler 5/8". Sonuçta aynı profilin önceki setiyle karşılaştırma görünür.
   Canlı setten sonra dinlenme sayacı ve **Sonraki seti başlat** vardır. Kontroller ışığı
   (karanlık / ters ışık) ve kadrajdaki diğer kişileri de gösterir. İlerleme sayfasında
   antrenmandaki setler arası değişim grafiği, **Antrenman raporu (PDF)** ve **Tüm oturumları
   indir (CSV)** düğmesi var. İyi bir seti **Bu seti referansım yap** ile işaretlersen sonraki
   setler onunla da karşılaştırılır. 1.4'te **şınav** eklendi (yandan çekim). Etiketli
   videolarla eşikleri veriye göre önermek için: `python -m formcheck calibrate`. Telefonu kamera yapmak için Gelişmiş ayarlar → Telefon kamerası adresi.
   "10. tekrar (11. hareket)" ifadesi, arada sayılmayan bir hareket olduğunu
   gösterir.
6. Deney için: `start_annotation_tool.bat` (etiketleme aracı) ve
   `EXPERIMENT_PROTOCOL.md`. Hazır veri seti için: `python -m formcheck batch` ve
   `python -m formcheck ml ...` (adımlar `RELEASE_FORMCHECK_1_2.md` içinde).
7. Gerçek kamera, gerçek MediaPipe çıkarımı ve Windows bu sürümde test
   edilmedi; sentetik test sonuçları gerçek insan performansı değildir.

## Version history

`RELEASE_V02.md` … `RELEASE_V09.md`, `RELEASE_V091.md` and
`RELEASE_FORMCHECK_1_0.md` … `RELEASE_FORMCHECK_1_6.md` describe each version. Older benchmark
files (`benchmark_v02.txt`, `benchmark_v07.txt`) are historical results.

## v0.9.1 research validity fixes

See `RELEASE_V091.md` and the updated `EXPERIMENT_PROTOCOL.md`. Use new v0.9.1 result records for experiments. Method comparison is calibration-only, and independent tests must use the frozen workflow. Overall and selective metrics are distinct. No real-human or camera validation is implied by the synthetic tests.
