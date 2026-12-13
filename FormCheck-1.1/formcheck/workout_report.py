"""Workout report (FormCheck 1.4): all real sets of one workout in one printable PDF.

Built only from the saved session summaries (no new measurement): a table of the sets,
the set-to-set chart (green until the first changed movement, red from there), the
starting forms of the sets side by side, and the usual limits of the method.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Dict, List
from xml.sax.saxutils import escape

from .exercises import get_exercise
from .history import history_entries
from .localization import METRIC_TR

EX_TR = {"squat": "Vücut ağırlığıyla squat", "curl": "Biceps curl", "pushup": "Şınav"}
ARM = {"left": ("left arm", "sol kol"), "right": ("right arm", "sağ kol")}


def workout_sets(base: Path, workout_id: str) -> List[Dict]:
    rows = [r for r in history_entries(base) if r["mode"] in ("live", "upload")
            and (r.get("group") or {}).get("workout_id") == workout_id]
    return sorted(rows, key=lambda r: (r["exercise"], r.get("arm") or "", (r["group"].get("set_number") or 0)))


def _chart(groups, tr) -> bytes:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    n = sum(len(v) for v in groups.values())
    fig, ax = plt.subplots(figsize=(7.2, 0.42 * n + 0.9))
    y, labels = 0, []
    for (ex, arm), sets in groups.items():
        for r in sets:
            total = (r.get("counted") or 0) + (r.get("left_out") or 0)
            c = r.get("change_attempt")
            ok_w = (c - 1) if c else total
            colour = "#1a7f37" if (c or r.get("status") == "ok") else "#8a8f98"
            ax.barh(y, ok_w, left=0.5, color=colour, height=0.6)
            if c:
                ax.barh(y, total - c + 1, left=c - 0.5, color="#c0362c", height=0.6)
                if r.get("confirmation_attempt"):
                    ax.plot(r["confirmation_attempt"], y, "o", color="white", markersize=4)
            name = (EX_TR.get(ex, ex) if tr else get_exercise(ex).display_name) + (f" · {ARM[arm][1 if tr else 0]}" if arm else "")
            labels.append(f"{name} · {'Set' if not tr else ''}{r['group'].get('set_number')}{'. set' if tr else ''}")
            y += 1
    ax.set_yticks(range(len(labels))); ax.set_yticklabels(labels, fontsize=8); ax.invert_yaxis()
    ax.set_xlabel("hareket" if tr else "movement", fontsize=8); ax.tick_params(axis="x", labelsize=8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=150); plt.close(fig)
    return buf.getvalue()


def create_workout_pdf(base: Path, workout_id: str, lang: str = "en") -> bytes:
    from matplotlib import get_data_path
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from .report import ACCENT, BAND, INK, INK2, ACADEMIC_TITLE

    sets = workout_sets(base, workout_id)
    if not sets:
        raise KeyError(workout_id)
    tr = lang == "tr"
    bi = lambda en, tur: tur if tr else en
    font = Path(get_data_path()) / "fonts" / "ttf"
    pdfmetrics.registerFont(TTFont("FCRegular", str(font / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("FCBold", str(font / "DejaVuSans-Bold.ttf")))
    st = getSampleStyleSheet()
    for s in st.byName.values():
        s.fontName = "FCRegular"
    st["Title"].fontName = st["Heading2"].fontName = "FCBold"
    st["Title"].alignment = 0
    st["Heading2"].textColor = colors.HexColor(ACCENT)
    small = ParagraphStyle("small", parent=st["BodyText"], fontSize=7.5, leading=10)
    P = lambda v, s="BodyText": Paragraph(escape(str(v if v not in (None, "") else "—")), st[s])

    def table(rows, widths):
        t = Table([[Paragraph(escape(str(x if x not in (None, "") else "—")), small) for x in row] for row in rows],
                  colWidths=widths, repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(BAND)),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8F9FE")]),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), .6, colors.HexColor(ACCENT))]))
        return t

    g0 = sets[0]["group"]
    dates = sorted(str(r.get("created", ""))[:16].replace("T", " ") for r in sets)
    story = [P(bi("Workout report", "Antrenman raporu") + f": {g0.get('workout_name') or '—'}", "Title"),
             P(f"{bi('Profile', 'Profil')}: {g0.get('profile_name') or '—'}  ·  {dates[0]} – {dates[-1]}  ·  {len(sets)} {bi('sets', 'set')}"),
             Spacer(1, 8)]
    groups: Dict = {}
    for r in sets:
        groups.setdefault((r["exercise"], r.get("arm")), []).append(r)
    head = [bi("Set", "Set"), bi("Counted", "Sayılan"), bi("Not counted", "Sayılmayan"), bi("Warm-up / start", "Isınma / başlangıç"),
            bi("Consistent", "Tutarlı"), bi("First change", "İlk değişim"), bi("Confirmed", "Doğrulandı"),
            bi("Changed", "Değişen"), bi("Visible", "Görünür")]
    for (ex, arm), rows in groups.items():
        spec = get_exercise(ex)
        name = (EX_TR.get(ex, ex) if tr else spec.display_name) + (f" · {ARM[arm][1 if tr else 0]}" if arm else "")
        label_tr = {m.label: METRIC_TR.get(m.key, m.label) for m in spec.metrics}
        data = [head]
        for r in rows:
            c = r.get("consistency") or {}
            data.append([r["group"].get("set_number"), r.get("counted"), r.get("left_out"),
                         f"{' '.join(map(str, r.get('warmup_reps') or [])) or '—'} / {'–'.join(map(str, (r.get('baseline_reps') or [])[:1] + (r.get('baseline_reps') or [])[-1:])) or '—'}",
                         f"{c.get('consistent')}/{c.get('assessed')}" if c.get("assessed") else "—",
                         r.get("change_attempt") or ("—" if r.get("status") == "ok" else bi("no decision", "karar yok")),
                         r.get("confirmation_attempt"),
                         "; ".join((label_tr.get(x, x) if tr else x) for x in (r.get("confirmation_metrics") or [])),
                         "—" if r.get("valid_frame_ratio") is None else f"{100 * r['valid_frame_ratio']:.0f} %"])
        story += [P(name, "Heading2"), table(data, [28, 44, 50, 70, 50, 50, 52, 116, 45]), Spacer(1, 6)]
        # starting forms of the sets side by side
        keys = [m for m in spec.metrics if m.primary and m.gates_baseline]
        sf = [[bi("Starting form (median)", "Başlangıç formu (medyan)")] + [f"{bi('Set', 'Set')} {r['group'].get('set_number')}" for r in rows]]
        for m in keys:
            vals = [((r.get("baseline") or {}).get(m.key) or {}).get("median") for r in rows]
            sf.append([METRIC_TR.get(m.key, m.label) if tr else m.label] +
                      [("—" if v is None else (f"{v:.1f}".replace(".", ",") if tr else f"{v:.1f}") + ("°" if m.unit == "deg" else " s")) for v in vals])
        w = max(40, min(80, int(330 / max(1, len(rows)))))
        story += [KeepTogether([table(sf, [175] + [w] * len(rows))]), Spacer(1, 10)]
    img = Image(io.BytesIO(_chart(groups, tr)))
    ratio = 505 / img.imageWidth
    img.drawWidth, img.drawHeight = img.imageWidth * ratio, img.imageHeight * ratio
    story += [P(bi("When did a lasting change start?", "Kalıcı değişim ne zaman başladı?"), "Heading2"), img,
              P(bi("Green until the first changed movement, red from there; a dot marks where the change was confirmed. "
                   "Grey: no decision for that set.",
                   "İlk değişen harekete kadar yeşil, oradan itibaren kırmızı; nokta değişimin doğrulandığı hareketi gösterir. "
                   "Gri: o set için karar yok."), "BodyText"),
              Spacer(1, 8),
              P(bi("Each set is compared with its own starting form; the counts do not measure correct technique, fatigue or safety. "
                   "Educational prototype; 2-D camera estimates. No medical advice.",
                   "Her set kendi başlangıç formuyla karşılaştırılır; sayılar doğru tekniği, yorgunluğu veya güvenliği ölçmez. "
                   "Eğitim amaçlı prototip; 2B kamera tahminleri. Tıbbi tavsiye değildir."), "BodyText")]
    sub = bi(ACADEMIC_TITLE, "Kişiselleştirilmiş egzersiz tekniği tutarlılık analizi")

    def header(canvas, doc):
        top = A4[1] - 30
        canvas.setFillColor(colors.HexColor(ACCENT)); canvas.roundRect(45, top - 22, 22, 22, 6, stroke=0, fill=1)
        canvas.setFillColor(colors.white); canvas.setFont("FCBold", 12); canvas.drawCentredString(56, top - 15.5, "F")
        canvas.setFillColor(colors.HexColor(INK)); canvas.setFont("FCBold", 11); canvas.drawString(74, top - 9, "FormCheck")
        canvas.setFillColor(colors.HexColor(INK2)); canvas.setFont("FCRegular", 7.5); canvas.drawString(74, top - 19.5, sub)
        canvas.setFont("FCRegular", 8); canvas.drawRightString(A4[0] - 45, 24, str(doc.page))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=45, rightMargin=45, topMargin=70, bottomMargin=45,
                            title=bi("FormCheck workout report", "FormCheck antrenman raporu"))
    doc.build(story, onFirstPage=header, onLaterPages=header)
    return buf.getvalue()
