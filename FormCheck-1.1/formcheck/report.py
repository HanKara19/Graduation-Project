"""Set report: CSV tables, JSON summary, trend charts and an HTML page."""

from __future__ import annotations

import base64
import csv
import html
import io
import json
import math
import threading
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .details import build_details
from .localization import METRIC_TR, RULE_TR, ROLE_TR, STATUS_TR
from .numbering import movement_ref
from .analysis import SessionAnalysis, metric_reliable  # noqa: E402
from .exercises import ExerciseSpec  # noqa: E402
from .reps import RepRecord  # noqa: E402

# FormCheck Light Mode tokens (see tools/theme_tokens.py); semantic colours match the beads in the app.
INK = "#111827"
INK2 = "#586170"
GRID = "#ECEEF2"
AXIS = "#C3C8D1"
BAND = "#EBEEFC"
ACCENT = "#3459E6"
C_BASE = "#53627E"
C_OK = "#1B7A4B"
C_DEV = "#B86E00"
C_CHANGE = "#B42323"

ACADEMIC_TITLE = "Personalized Exercise Technique Consistency Analysis"

# Shared stylesheet of the HTML reports (English and Turkish). Printable: light only, no external resources.
REPORT_CSS = f"""
:root{{--ink:{INK};--ink-2:{INK2};--line:#DFE3EA;--line-2:{GRID};--bg:#F8F9FE;--surface:#fff;--acc:{ACCENT};--tint:{BAND};
--base:{C_BASE};--ok:{C_OK};--warn:{C_DEV};--bad:{C_CHANGE}}}
*{{box-sizing:border-box}}
body{{font:15px/1.5 Inter,"Segoe UI",system-ui,-apple-system,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg);margin:0}}
.wrap{{max-width:1080px;margin:0 auto;padding:0 20px 40px}}
.brand{{display:flex;align-items:center;gap:12px;padding:18px 20px;max-width:1080px;margin:0 auto}}
.brand .logo{{width:34px;height:34px;border-radius:10px;background:var(--acc);color:#fff;font-weight:800;display:grid;place-items:center;font-size:18px}}
.brand b{{font-size:18px}} .brand small{{display:block;color:var(--ink-2);font-size:12px}}
.brand .lang{{margin-left:auto;font-weight:600;color:var(--acc);text-decoration:none;border:1px solid var(--line);border-radius:999px;padding:6px 14px;background:var(--surface)}}
h1{{font-size:26px;line-height:1.2;margin:8px 0 6px;letter-spacing:-.01em}} h2{{font-size:17px;margin:30px 0 10px}}
.meta{{color:var(--ink-2);font-size:12.5px}}
.card{{border:1px solid var(--line);border-left:5px solid var(--status,var(--acc));background:var(--surface);border-radius:16px;padding:16px 20px;margin:18px 0;line-height:1.5}}
.stats{{display:flex;flex-wrap:wrap;gap:12px 28px;margin:10px 0 0;color:var(--ink-2);font-size:13px}} .stats div b{{font-size:26px;display:block;color:var(--ink)}}
img{{max-width:100%;border:1px solid var(--line);border-radius:12px;background:#fff}}
.table{{overflow:auto;border:1px solid var(--line);border-radius:12px;background:var(--surface)}}
table{{border-collapse:collapse;font-size:12.5px;width:100%;background:var(--surface)}}
th{{background:var(--tint);color:var(--ink);font-weight:700}} th,td{{border-bottom:1px solid var(--line-2);padding:7px 8px;text-align:right;vertical-align:top}}
th:first-child,td:first-child,td:nth-child(2),th:nth-child(2){{text-align:left}} td.notes{{text-align:left;color:var(--ink-2);max-width:320px}}
tr.change td:first-child{{box-shadow:inset 4px 0 0 var(--bad)}} tr.dev td:first-child{{box-shadow:inset 4px 0 0 var(--warn)}}
tr.out td{{color:var(--ink-2)}} .disc{{color:var(--ink-2);font-size:12px;margin:28px 0}}
a{{color:var(--acc)}}
@media print{{body{{background:#fff}} .brand .lang{{display:none}} .card,.table,img{{break-inside:avoid}}}}
"""


def _brand(other_href: str, other_label: str, lang: str) -> str:
    """FormCheck header of the HTML reports: product name, academic title, link to the other language."""
    sub = "Kişiselleştirilmiş egzersiz tekniği tutarlılık analizi" if lang == "tr" else ACADEMIC_TITLE
    return (f"<header class='brand'><span class='logo' aria-hidden='true'>F</span><span><b>FormCheck</b><small>{html.escape(sub)}</small></span>"
            f"<a class='lang' href='{other_href}' hreflang='{'en' if lang == 'tr' else 'tr'}'>{html.escape(other_label)}</a></header>")

DISCLAIMER = ("Educational prototype. Values are 2-D camera estimates; a change in a measurement does not "
              "prove fatigue, pain or injury risk, and this is not medical advice.")


def _style(ax):
    ax.set_facecolor("white")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def trend_figure(spec: ExerciseSpec, reps: Sequence[RepRecord], analysis: SessionAnalysis,
                 metrics: Optional[Sequence[str]] = None, title: Optional[str] = None, lang="en"):
    tr = lang == "tr"
    counted = list(reps)
    keys = list(metrics) if metrics else [m.key for m in spec.metrics if m.primary][:4]
    n = len(keys)
    fig, axes = plt.subplots(n, 1, figsize=(8.0, 1.9 * n + 0.9), sharex=True, squeeze=False)
    axes = axes[:, 0]
    xs_all = list(range(1, len(counted)+1))
    for ax, key in zip(axes, keys):
        _style(ax)
        m = spec.metric(key)
        b = analysis.baseline.get(key)
        xs = xs_all
        ys = [r.metrics.get(key, math.nan) if r.quality_ok and metric_reliable(r, key) and r.status in ("counted", "incomplete") else math.nan for r in counted]
        ax.plot(xs, ys, color=AXIS, linewidth=1.5, zorder=1)
        if b is not None:
            lo, hi = b.median - b.threshold, b.median + b.threshold
            if m.direction != "lower_worse":
                ax.axhline(hi, color=C_DEV, linestyle=(0, (2, 3)), linewidth=1)
            if m.direction != "higher_worse":
                ax.axhline(lo, color=C_DEV, linestyle=(0, (2, 3)), linewidth=1)
            ax.axhline(b.median, color=C_BASE, linewidth=1, linestyle=(0, (4, 3)), zorder=1)
        for attempt, (r, y) in enumerate(zip(counted, ys), 1):
            if not math.isfinite(y):
                continue
            v = analysis.attempt_verdict(attempt)
            flagged = v is not None and any(d.metric == key for d in v.deviations)
            if v is not None and v.role == "baseline":
                ax.scatter(attempt, y, marker="s", s=46, color=C_BASE, zorder=3, edgecolor="white", linewidth=1.5)
            elif v is not None and v.role == "warmup":
                ax.scatter(attempt, y, marker="s", s=46, facecolor="white", edgecolor="#8a8f98", zorder=3, linewidth=1.5)
            elif v is not None and v.role == "uncertain":
                ax.scatter(attempt, y, marker="o", s=46, facecolor="white", edgecolor=C_BASE, zorder=3)
            elif flagged and any(k == key for k, _ in v.confirmed_signatures):
                ax.scatter(attempt, y, marker="D", s=52, color=C_CHANGE, zorder=4, edgecolor="white", linewidth=1.5)
            elif flagged:
                ax.scatter(attempt, y, marker="^", s=60, color=C_DEV, zorder=4, edgecolor="white", linewidth=1.5)
            elif not r.counted:
                ax.scatter(attempt, y, marker="x", s=46, color=C_DEV, zorder=3)
            else:
                ax.scatter(attempt, y, marker="o", s=46, color=C_OK, zorder=3, edgecolor="white", linewidth=1.5)
        if analysis.change_attempt is not None:
            ax.axvline(analysis.change_attempt - 0.5, color=C_CHANGE, linewidth=1, linestyle=(0, (2, 2)))
        ax.set_ylabel("°" if m.unit == "deg" else m.unit, color=INK2, fontsize=9)
        ax.set_title(METRIC_TR.get(key, m.label) if tr else m.label, loc="left", fontsize=10, color=INK, pad=4)
    if xs_all:
        axes[-1].set_xticks(xs_all[::max(1, math.ceil(len(xs_all)/20))])
    axes[-1].set_xlabel("Hareket numarası" if tr else "Movement number", color=INK2, fontsize=9)
    if analysis.change_attempt is not None:
        axes[0].annotate(("İlk değişim: " + movement_ref(analysis.change_rep, analysis.change_attempt, "tr") if tr
                          else "first clear change: " + movement_ref(analysis.change_rep, analysis.change_attempt)),
                         xy=(analysis.change_attempt - 0.5, 1.0), xycoords=("data", "axes fraction"),
                         xytext=(-6, -2), textcoords="offset points", color=C_CHANGE, fontsize=9, va="top",
                         ha="right")
    from matplotlib.lines import Line2D
    handles = [
        Line2D([], [], marker="s", linestyle="", color=C_BASE, label="referans" if tr else "baseline rep"),
        Line2D([], [], marker="o", linestyle="", color=C_OK, label="tutarlı" if tr else "consistent"),
        Line2D([], [], marker="^", linestyle="", color=C_DEV, label="tekil sapma" if tr else "single deviation"),
        Line2D([], [], marker="D", linestyle="", color=C_CHANGE, label="doğrulanmış değişim" if tr else "confirmed change"),
        Line2D([], [], marker="o", linestyle="", markerfacecolor="white", markeredgecolor=C_BASE,
               label="belirsiz takip" if tr else "unclear tracking"),
        Line2D([], [], marker="x", linestyle="", color=C_DEV, label="eksik" if tr else "incomplete"),
    ]
    if analysis.warmup_reps:
        handles.append(Line2D([], [], marker="s", linestyle="", markerfacecolor="white", markeredgecolor="#8a8f98",
                              label="ısınma" if tr else "warm-up rep"))
    fig.legend(handles=handles, loc="upper center", ncol=3, frameon=False, fontsize=8.5,
               bbox_to_anchor=(0.5, 0.995 if not title else 0.955))
    if title:
        fig.suptitle(title, x=0.02, ha="left", fontsize=12, color=INK, y=0.995)
    fig.tight_layout(rect=(0, 0, 1, 0.91 if title else 0.93))
    return fig


def angle_figure(spec: ExerciseSpec, times: Sequence[float], angles: Sequence[float],
                 reps: Sequence[RepRecord], title: Optional[str] = None, lang="en"):
    tr = lang == "tr"
    fig, ax = plt.subplots(figsize=(8.0, 2.6))
    _style(ax)
    for r in reps:
        colour = "#e9f2fc" if r.counted else "#fdeee6"
        ax.axvspan(r.t_start, r.t_end, color=colour, zorder=0)
        if r.counted:
            ax.text((r.t_start + r.t_end) / 2, 1.0, str(r.number), transform=ax.get_xaxis_transform(),
                    ha="center", va="bottom", fontsize=8, color=INK2)
        else:
            ax.text((r.t_start + r.t_end) / 2, 1.0, "x", transform=ax.get_xaxis_transform(),
                    ha="center", va="bottom", fontsize=8, color=C_CHANGE)
    ax.plot(times, angles, color=C_OK, linewidth=1.6)
    th = spec.thresholds
    ax.axhline(th.count, color=AXIS, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(times[0] if times else 0, th.count, (f" sayım eşiği {th.count:.0f}°" if tr else f" count threshold {th.count:.0f}°"), va="bottom",
            fontsize=8, color=INK2)
    ax.set_ylabel(("Diz açısı" if spec.primary_angle == "knee_angle" else "Dirsek açısı") + " (°)" if tr else f"{spec.primary_label} (°)", color=INK2, fontsize=9)
    ax.set_xlabel("Zaman (s)" if tr else "Time (s)", color=INK2, fontsize=9)
    if title:
        ax.set_title(title, loc="left", fontsize=11, color=INK, pad=14)
    fig.tight_layout()
    return fig


def _fig_b64(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=140)
    return base64.b64encode(buf.getvalue()).decode()


_REPORT_LOCK = threading.Lock()

def save_outputs(*args, **kwargs):
    with _REPORT_LOCK:
        return _save_outputs(*args, **kwargs)

def _save_outputs(out_dir: Path, spec: ExerciseSpec, reps: Sequence[RepRecord], analysis: SessionAnalysis,
                 frame_log: Sequence[Dict], meta: Dict) -> Dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, Path] = {}

    # Per-frame log (time, validity, features) - raw material for later tuning.
    if frame_log:
        keys = sorted({k for row in frame_log for k in row})
        p = out_dir / "frames.csv"
        with p.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            for row in frame_log:
                w.writerow({k: ("" if isinstance(row.get(k), float) and not math.isfinite(row.get(k)) else row.get(k))
                            for k in keys})
        paths["frames"] = p

    # Per-repetition table.
    detail_data = build_details(spec, reps, analysis)
    rows = [r.to_dict() for r in reps]
    for attempt, row in enumerate(rows, 1):
        row["attempt_id"] = attempt
        detail = detail_data["attempts"][attempt-1]
        row.update({k: (detail["phases"] or {}).get(k) for k in ("toward_peak_s", "near_peak_s", "return_s")})
        row.update({"pattern_rmse_deg": detail["pattern_difference"]["rmse_deg"], "pattern_coverage": detail["pattern_difference"]["coverage"]})
        row.update({f"coverage_{k}": round(v, 3) for k,v in reps[attempt-1].metric_coverage.items()})
        v = analysis.attempt_verdict(attempt)
        row["role"] = v.role if v else "left_out"
        row["deviations"] = " | ".join(d.text() for d in v.deviations) if v else ""
        row["rule_failures"] = " | ".join(v.rule_failures) if v else ""
        row["confirmed_change"] = v.confirmed_change if v else False
    if rows:
        keys = list(rows[0].keys())
        for row in rows:
            for k in row:
                if k not in keys:
                    keys.append(k)
        p = out_dir / "reps.csv"
        with p.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
        paths["reps"] = p

    details = out_dir / "details.json"
    details.write_text(json.dumps(detail_data, allow_nan=False), encoding="utf-8")
    paths["details"] = details
    summary = {"meta": meta, "analysis": analysis.to_dict(), "insights": detail_data["insights"], "disclaimer": DISCLAIMER}
    p = out_dir / "summary.json"
    p.write_text(json.dumps(summary, indent=2))
    paths["summary"] = p

    trend_b64 = angle_b64 = ""
    if any(r.counted for r in reps):
        fig = trend_figure(spec, reps, analysis)
        p = out_dir / "trend.png"
        fig.savefig(p, dpi=160)
        trend_b64 = base64.b64encode(p.read_bytes()).decode()
        plt.close(fig)
        paths["trend"] = p
    times = [row["t"] for row in frame_log if "t" in row]
    angles = [row.get(spec.primary_angle, math.nan) for row in frame_log]
    if times:
        fig = angle_figure(spec, times, angles, reps)
        p = out_dir / "angle_timeline.png"
        fig.savefig(p, dpi=160)
        angle_b64 = base64.b64encode(p.read_bytes()).decode()
        plt.close(fig)
        paths["angle"] = p

    p = out_dir / "report.html"
    p.write_text(_html(spec, reps, analysis, meta, trend_b64, angle_b64, detail_data), encoding="utf-8")
    paths["html"] = p
    tr_trend = tr_angle = ""
    if any(r.counted for r in reps):
        fig = trend_figure(spec, reps, analysis, lang="tr")
        paths["trend_tr"] = out_dir / "trend_tr.png"
        fig.savefig(paths["trend_tr"], dpi=160)
        tr_trend = base64.b64encode(paths["trend_tr"].read_bytes()).decode()
        plt.close(fig)
    if times:
        fig = angle_figure(spec, times, angles, reps, lang="tr")
        paths["angle_tr"] = out_dir / "angle_timeline_tr.png"
        fig.savefig(paths["angle_tr"], dpi=160)
        tr_angle = base64.b64encode(paths["angle_tr"].read_bytes()).decode()
        plt.close(fig)
    paths["html_tr"] = out_dir / "report_tr.html"
    paths["html_tr"].write_text(_html_tr(spec, analysis, detail_data, tr_trend, tr_angle, meta), encoding="utf-8")
    from .pdf_report import create_pdf
    for lang in ("en", "tr"):
        key = "pdf" if lang == "en" else "pdf_tr"
        paths[key] = out_dir / ("report.pdf" if lang == "en" else "report_tr.pdf")
        create_pdf(paths[key], spec, analysis, detail_data, meta, lang)
    return paths


def perf_lines(meta: Dict, lang: str = "en") -> List[Tuple[str, str]]:
    """Recording/processing facts for reports (label, value)."""
    P = meta.get("performance") or {}
    frames, valid = meta.get("frames"), meta.get("frames_with_body")
    tr = lang == "tr"
    def f(v, unit="", d=1):
        if v is None:
            return "—"
        txt = f"{v:.{d}f}"
        return (txt.replace(".", ",") if tr else txt) + unit
    ratio = (valid / frames) if frames else None
    vis = meta.get("visibility") or {}
    rows = [
        ("Vücudun göründüğü kareler" if tr else "Frames with the body visible",
         "—" if ratio is None else (f"%{100 * ratio:.0f}" if tr else f"{100 * ratio:.0f}%") + f" ({valid}/{frames})"),
    ]
    if not P:   # synthetic demo / older sessions: nothing was measured
        rows.append(("İşleme hızı" if tr else "Processing speed",
                     "ölçülmedi (kamera/video işlenmedi)" if tr else "not measured (no camera or video was processed)"))
    else:
      rows += [
        ("Saniyede işlenen kare" if tr else "Processed frames per second", f(P.get("average_processed_fps"))),
        ("Kare başına işleme (medyan / p95)" if tr else "Processing per frame (median / p95)",
         f"{f(P.get('median_frame_ms'), ' ms', 0)} / {f(P.get('p95_frame_ms'), ' ms', 0)}"),
        ("Toplam işleme süresi" if tr else "Total processing time", f(P.get("processing_time_s"), " s")),
        ("Kareler arası en büyük boşluk" if tr else "Largest gap between analysed frames",
         f(P.get("max_analysis_gap_s"), " s", 2)),
        ("Takip sınırını aşan boşluk" if tr else "Gaps over the tracking limit",
         str(P.get("gaps_over_tracking_limit", 0))),
      ]
    if vis.get("warning"):
        rows.append(("Görünürlük uyarısı" if tr else "Visibility warning",
                     (f"{vis.get('out_of_range')} değer 0–1 dışında" if tr else f"{vis.get('out_of_range')} values outside 0–1")))
    return rows


def _html(spec, reps, analysis: SessionAnalysis, meta, trend_b64, angle_b64, detail_data) -> str:
    esc = html.escape
    # card accent follows the verdict, like the result card in the app
    status_colour = (C_CHANGE if analysis.change_attempt is not None else C_DEV if analysis.possible_change_attempt is not None else
                     {"ok": C_OK, "no_baseline": C_DEV, "uncertain": C_DEV, "no_reps": C_CHANGE}.get(analysis.status, INK2))
    rows_html = []
    metric_keys = [m.key for m in spec.metrics]
    head = "".join(f"<th>{esc(spec.metric(k).label)}</th>" for k in metric_keys)
    for attempt, r in enumerate(reps, 1):
        v = analysis.attempt_verdict(attempt)
        role = v.role if v else "left out"
        cls = ""
        if v and v.confirmed_change:
            cls = "change"
        elif v and v.deviations:
            cls = "dev"
        elif not r.counted:
            cls = "out"
        cells = "".join(
            f"<td>{'' if not math.isfinite(r.metrics.get(k, math.nan)) else f'{r.metrics[k]:.1f}'}</td>"
            for k in metric_keys)
        notes = []
        if any(v < .75 for v in r.metric_coverage.values()):
            notes.append("Low metric coverage: " + ", ".join(k for k,v in r.metric_coverage.items() if v < .75))
        if v:
            notes += [d.text() for d in v.deviations]
            notes += [f"check: {x}" for x in v.rule_failures]
            notes += [f"not measured reliably: {rule.key}" for rule in spec.rules if r.number in analysis.rule_unknown.get(rule.key, [])]
        if not r.counted:
            notes.append(f"{r.status}: {r.reason}")
        if not r.quality_ok:
            notes.append(f"{r.missing_ratio:.0%} frames without reliable body points")
        rows_html.append(
            f"<tr class='{cls}'><td>{attempt}</td><td>{r.number or '-'}</td><td>{esc(role)}</td>{cells}"
            f"<td class='notes'>{esc('; '.join(notes))}</td></tr>")
    meta_html = " · ".join(f"{esc(str(k))}: {esc(str(v))}" for k, v in meta.items())
    imgs = ""
    if trend_b64:
        imgs += f"<h2>Movement trend vs. personal baseline</h2><img src='data:image/png;base64,{trend_b64}'>"
    if angle_b64:
        imgs += f"<h2>{esc(spec.primary_label)} over time</h2><img src='data:image/png;base64,{angle_b64}'>"
    score = detail_data["insights"]["consistency"]
    perf_html = ("<h2>Recording and processing</h2><div class='table'><table>" + "".join(
        f"<tr><td style='text-align:left'>{esc(k)}</td><td>{esc(v)}</td></tr>" for k, v in perf_lines(meta)) + "</table></div>")
    insight_html = perf_html + (f"<h2>Movements after the baseline</h2><p><b>Consistent movements: {score['consistent']}/{score['assessed']}</b> · "
                    f"Deviating movements: {score['deviating']} · Uncertain movements: {score['uncertain']} · "
                    f"Not counted: {score['not_counted']}</p><p>These counts compare each movement with your own baseline. "
                    f"They do not measure correct technique or safety.</p>"
                    "<p>Phase estimates and normalized curve RMSE are provided in reps.csv and details.json. "
                    "Phase estimates are descriptive. Curve RMSE participates in the decision when a sufficient baseline curve model is available. Prototype limits require calibration.</p>")
    q = analysis.baseline_quality
    if q:
        diagnostics = "; ".join(f"{m['label']}: range {m['range']} {m['unit']} / limit {m['limit']} {m['unit']}" for m in q['metrics'])
        insight_html += f"<h2>Baseline diagnostics</h2><p>{esc(q['status'])} · candidate reps {esc(str(q['candidate_reps']))}</p><p>{esc(diagnostics)}</p>"
        p = analysis.pattern_model
        insight_html += (f"<p>Experimental pattern RMSE threshold: {p['median']+p['tolerance']:.2f}°</p>" if p else "<p>Pattern detector unavailable: insufficient reference curves.</p>")
    return f"""<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>{esc(spec.display_name)} - technique consistency report · FormCheck</title>
<style>{REPORT_CSS}.card{{--status:{status_colour}}}</style></head><body>
{_brand('report_tr.html', 'Türkçe', 'en')}<main class='wrap'><h1>{esc(spec.display_name)} — technique consistency report</h1>
<div class='meta'>{meta_html}</div>
<div class='card'>{esc(analysis.message)}
<div class='stats'><div><b>{analysis.counted_reps}</b>reps counted</div>
<div><b>{analysis.left_out}</b>movements left out</div>
<div><b>{esc(movement_ref(analysis.change_rep, analysis.change_attempt)) if analysis.change_attempt else '–'}</b>first change</div>
<div><b>{esc(movement_ref(analysis.confirmation_rep, analysis.confirmation_attempt)) if analysis.confirmation_attempt else '–'}</b>confirmed at</div>
<div><b>{', '.join(map(str, analysis.baseline_reps)) or '–'}</b>baseline reps</div>
<div><b>{', '.join(map(str, analysis.warmup_reps)) or '–'}</b>warm-up reps</div></div></div>
{insight_html}
{imgs}
<h2>Per-repetition measurements</h2>
<div class='table'><table><tr><th>Movement</th><th>Counted rep</th><th>Role</th>{head}<th>Notes</th></tr>{''.join(rows_html)}</table></div>
<p class='disc'>{esc(DISCLAIMER)}</p></main>
</body></html>"""


def _html_tr(spec, analysis, D, trend, angle, meta):
    E = lambda v: html.escape(str(v))
    def num(v):
        return '—' if v is None else E(v).replace('.', ',')
    title = {'squat': 'Vücut ağırlığıyla squat', 'curl': 'Biceps curl', 'pushup': 'Şınav'}.get(spec.name, spec.display_name) + ' — Teknik tutarlılık raporu'
    C=D['insights']['consistency']; Q=D['insights']['baseline_quality']; P=D['insights']['pattern_model']; dash=D['insights']['dashboard']
    message = (f"İlk değişim: {movement_ref(analysis.change_rep, analysis.change_attempt, 'tr')}; doğrulama: {movement_ref(analysis.confirmation_rep, analysis.confirmation_attempt, 'tr')}." if analysis.change_attempt is not None else
               f"Olası değişim: {movement_ref(analysis.possible_change_rep, analysis.possible_change_attempt, 'tr')}; doğrulanmadı." if analysis.possible_change_attempt is not None else
               'Doğrulanmış kalıcı değişim bulunmadı.' if analysis.status=='ok' else 'Değerlendirilebilen hareketlerde kalıcı değişim doğrulanmadı; bütün set için kesin karar verilemiyor.' if analysis.status=='uncertain' else 'Güvenilir değişim kararı için veri yetersiz veya belirsiz.')
    metrics=D['metrics']
    headings=''.join('<th>'+E(METRIC_TR.get(m['key'],m['label']))+' ('+('°' if m['unit']=='deg' else 's')+')</th>' for m in metrics)
    rows=[]
    for r in D['attempts']:
        vals=''.join('<td>'+num(r['metrics'].get(m['key']))+'</td>' for m in metrics)
        notes=[METRIC_TR.get(d['metric'], d['label'])+': '+num(d['delta'])+('°' if d['unit']=='deg' else ' s') for d in r['deviations']]
        notes += [RULE_TR.get(k,k)+': '+{'fail':'geçmedi','unknown':'ölçülemedi'}[v] for k,v in r['rules'].items() if v!='pass']
        rows.append(f"<tr><td>{r['attempt_id']}</td><td>{num(r['number'])}</td><td>{E(STATUS_TR.get(r['status'],r['status']))}</td><td>{E(ROLE_TR.get(r['role'],r['role']))}</td>{vals}<td>{E('; '.join(notes))}</td></tr>")
    imgs=''.join(f'<h2>{h}</h2><img alt="{h}" src="data:image/png;base64,{img}">' for h,img in [('Kişisel referansa göre hareket eğilimi',trend),('Zamana göre eklem açısı',angle)] if img)
    diag='; '.join(f"{METRIC_TR.get(m['metric'],m['label'])}: {num(m['range'])} / {num(m['limit'])}" for m in Q['metrics']) if Q else '—'
    qstatus={'ready':'Kabul edildi','unstable':'Kararsız','building':'Yetersiz'}.get(Q.get('status') if Q else None,'—')
    rules=dash['rules']
    return f"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(title)} · FormCheck</title><style>{REPORT_CSS}td,th{{text-align:left}}.card h2{{margin-top:4px}}</style></head><body>{_brand('report.html', 'English', 'tr')}<main class="wrap"><h1>{E(title)}</h1><p>{E(meta.get('created',''))} · {E({'demo':'Sentetik demo','upload':'Yüklenen video','live':'Web kamera'}.get(meta.get('mode'),'Yerel analiz'))}</p><div class="card"><h2>{E(message)}</h2><p>Toplam hareket: {dash['attempts']} · Tam tekrar: {analysis.counted_reps} · Sayılmayan: {analysis.left_out} · Referans tekrarları: {E(', '.join(map(str,analysis.baseline_reps)) or '—')} · Isınma tekrarları: {E(', '.join(map(str,analysis.warmup_reps)) or '—')}</p><p><b>Tutarlı hareketler: {C['consistent']}/{C['assessed']}</b> · Sapan hareketler: {C['deviating']} · Belirsiz hareketler: {C['uncertain']} · Sayılmayan: {C['not_counted']}</p><p>Bu sayılar her hareketi senin kendi referansınla karşılaştırır; doğru tekniği veya güvenliği ölçmez.</p>{''.join(f'<p>{E(k)}: {E(v)}</p>' for k, v in perf_lines(meta, 'tr'))}<p>Teknik kontroller (hareket × kural): {rules['pass']} geçti, {rules['fail']} geçmedi, {rules['unknown']} ölçülemedi.</p></div><h2>Referans güvenilirliği</h2><p>{E(qstatus)} · {E(diag)}</p><p>Hareket eğrisi RMSE deneysel eşik: {num(P['median']+P['tolerance']) if P else 'Yetersiz eğri verisi'}.</p>{imgs}<h2>Hareket bazlı ölçümler</h2><div class="table"><table><thead><tr><th>Girişim</th><th>Tekrar</th><th>Durum</th><th>Rol</th>{headings}<th>Sapmalar ve kontroller</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div><p>Faz süreleri ve eğri ölçümleri reps.csv ve details.json dosyalarında bulunur. Eşikler gerçek kayıtlarla kalibre edilmelidir.</p><p>Eğitim amaçlı prototip. Ölçümler iki boyutlu kamera tahminleridir. Değişim yorgunluğu, ağrıyı veya sakatlanma riskini kanıtlamaz; tıbbi tavsiye değildir.</p></main></body></html>"""
