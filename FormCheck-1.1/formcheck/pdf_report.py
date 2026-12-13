"""Printable bilingual analysis summary. Uses Matplotlib's bundled Unicode font."""
from .numbering import movement_ref
from pathlib import Path
from xml.sax.saxutils import escape
from matplotlib import get_data_path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from .localization import METRIC_TR


def _num(v, tr):
    if not isinstance(v, (int, float)):
        return '—' if v is None else str(v)
    t = f'{v:.1f}'
    return t.replace('.', ',') if tr else t


def create_pdf(path, spec, analysis, details, meta, lang):
    from .report import perf_lines, ACCENT, INK, INK2, BAND, C_DEV, ACADEMIC_TITLE  # local import: report imports this module
    tr = lang == 'tr'
    bi = lambda en, tur: tur if tr else en
    font = Path(get_data_path()) / 'fonts' / 'ttf'
    pdfmetrics.registerFont(TTFont('FCRegular', str(font/'DejaVuSans.ttf')))
    pdfmetrics.registerFont(TTFont('FCBold', str(font/'DejaVuSans-Bold.ttf')))
    styles = getSampleStyleSheet()
    for s in styles.byName.values():
        s.fontName = 'FCRegular'
    styles['Title'].fontName = styles['Heading2'].fontName = 'FCBold'
    styles['Title'].textColor = colors.HexColor(INK)
    styles['Title'].alignment = 0
    styles['Heading2'].textColor = colors.HexColor(ACCENT)
    styles['BodyText'].leading = 14
    small = ParagraphStyle('small', parent=styles['BodyText'], fontSize=8, leading=11)
    def para(value, style='BodyText'):
        return Paragraph(escape(str(value if value is not None else '—')), styles[style])
    def table(rows, widths):
        t = Table([[Paragraph(escape(str(x if x is not None else '—')), small) for x in row] for row in rows], colWidths=widths, repeatRows=1, hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor(BAND)),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F8F9FE')]),('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('LINEBELOW',(0,0),(-1,0),.6,colors.HexColor(ACCENT))]))
        return t
    a = analysis.to_dict(); C = details['insights']['consistency']; g = meta.get('group') or {}
    title = bi('Exercise technique consistency', 'Egzersiz tekniği tutarlılığı')
    exercise = bi(spec.display_name, {'squat': 'Vücut ağırlığıyla squat', 'curl': 'Biceps curl', 'pushup': 'Şınav'}.get(spec.name, spec.display_name))
    story = [para(title,'Title'),para(exercise + '  |  ' + str(meta.get('created',''))),Spacer(1,8)]
    if meta.get('mode')=='demo' or meta.get('model')=='synthetic' or 'synthetic' in str(meta.get('source','')).lower():
        warn = ParagraphStyle('warn', parent=styles['Heading2'], textColor=colors.HexColor(C_DEV), fontSize=11.5)
        story.append(Paragraph(escape(bi('SYNTHETIC TEST DATA — not real-world validation','SENTETİK TEST VERİSİ — gerçek dünya doğrulaması değildir')), warn))
    story += [para(bi('Session summary','Oturum özeti'),'Heading2'),table([
        [bi('Metric','Metrik'),bi('Result','Sonuç')],
        [bi('Profile / workout / set','Profil / antrenman / set'), ' / '.join(str(g.get(k) or '—') for k in ('profile_name','workout_name','set_number'))],
        [bi('Completed repetitions','Tam tekrar'),a['counted_reps']],
        [bi('Uncounted movements','Sayılmayan hareket'),a['left_out_movements']],
        [bi('Baseline repetitions','Referans tekrarları'),', '.join(map(str,a['baseline_reps'])) or '—'],
        [bi('Warm-up repetitions','Isınma tekrarları'),', '.join(map(str,a.get('warmup_reps') or [])) or '—'],
        [bi('Confirmation length','Doğrulama uzunluğu'),meta.get('persistence',2)],
        [bi('First confirmed change','İlk doğrulanmış değişim'),movement_ref(a['first_change_rep'],a['first_change_attempt'],lang) if a['first_change_attempt'] else '—'],
        [bi('Confirmed at','Doğrulandığı hareket'),movement_ref(a['confirmation_rep'],a['confirmation_attempt'],lang) if a['confirmation_attempt'] else '—'],
        [bi('Possible change','Olası değişim'),movement_ref(a['possible_change_rep'],a['possible_change_attempt'],lang) if a['possible_change_attempt'] else '—'],
        [bi('Consistent movements','Tutarlı hareketler'),f"{C['consistent']}/{C['assessed']}" if C['assessed'] else '—'],
        [bi('Deviating movements','Sapan hareketler'),str(C.get('deviating','—'))],
        [bi('Uncertain movements','Belirsiz hareketler'),str(C.get('uncertain','—'))],
        [bi('Not counted after baseline','Referans sonrası sayılmayan'),str(C.get('not_counted','—'))],
        [bi('Baseline status','Referans durumu'), {'ready':bi('Ready','Hazır'),'unstable':bi('Unstable','Kararsız'),'building':bi('Insufficient','Yetersiz')}.get(a['baseline_quality'].get('status'),bi('Unknown','Belirsiz'))],
        *[[k, v] for k, v in perf_lines(meta, lang)],
        [bi('Model / software','Model / yazılım'),str(meta.get('model') or '—')+' / '+str(meta.get('version') or '—')],
        [bi('Actual resolution','Gerçek çözünürlük'),' × '.join(map(str,meta.get('actual_resolution') or [])) or '—'],
    ],[195,310]),Spacer(1,12),para(bi('Interpretation','Yorum'),'Heading2')]
    if a['first_change_attempt'] is not None: message = bi('Persistent deviation detected in the measured features.','Ölçülen özelliklerde kalıcı sapma tespit edildi.')
    elif a['possible_change_attempt'] is not None: message = bi('Possible deviation; not yet confirmed.','Olası sapma; henüz doğrulanmadı.')
    elif a['status']=='ok': message = bi('No confirmed change in the assessed movements.','Değerlendirilen hareketlerde doğrulanmış değişim yok.')
    elif a['status']=='uncertain': message = bi('No persistent change confirmed in assessable movements; the full set is uncertain.','Değerlendirilebilen hareketlerde kalıcı değişim doğrulanmadı; tüm set için kesin karar verilemiyor.')
    else: message = bi('Insufficient or uncertain data for a reliable decision.','Güvenilir karar için yetersiz veya belirsiz veri.')
    story += [para(message),para(bi('These counts compare movements with your own baseline; they do not measure correct technique or safety. Educational prototype; 2D camera estimates and experimental thresholds. No medical advice.','Bu sayılar hareketleri kendi referansınla karşılaştırır; doğru tekniği veya güvenliği ölçmez. Eğitim amaçlı prototip; 2B kamera tahminleri ve deneysel eşikler. Tıbbi tavsiye değildir.'))]
    if a['change_details']:
        rows=[[bi('Changed metric','Değişen metrik'),bi('Reference','Referans'),bi('Observed','Ölçülen')]]
        for d in a['change_details']:
            rows.append([METRIC_TR.get(d['metric'], d['metric']) if tr else d.get('label',d['metric']),_num(d.get('baseline'),tr),_num(d.get('value'),tr)])
        story += [Spacer(1,8),KeepTogether([table(rows,[275,115,115])])]
    for name, heading in [('trend',bi('Movement trends','Hareket eğilimleri')),('angle_timeline',bi('Angle timeline','Açı zaman çizelgesi'))]:
        imgpath=path.parent/(name+('_tr' if tr else '')+'.png')
        if imgpath.is_file():
            img=Image(str(imgpath)); ratio=min(505/img.imageWidth,540/img.imageHeight); img.drawWidth=img.imageWidth*ratio; img.drawHeight=img.imageHeight*ratio
            story += [PageBreak(),para(heading,'Heading2'),img]
    sub = bi(ACADEMIC_TITLE, 'Kişiselleştirilmiş egzersiz tekniği tutarlılık analizi')
    def footer(canvas, doc):
        # FormCheck header band: logo mark, product name, academic title
        top = A4[1] - 30
        canvas.setFillColor(colors.HexColor(ACCENT)); canvas.roundRect(45, top - 22, 22, 22, 6, stroke=0, fill=1)
        canvas.setFillColor(colors.white); canvas.setFont('FCBold', 12); canvas.drawCentredString(56, top - 15.5, 'F')
        canvas.setFillColor(colors.HexColor(INK)); canvas.setFont('FCBold', 11); canvas.drawString(74, top - 9, 'FormCheck')
        canvas.setFillColor(colors.HexColor(INK2)); canvas.setFont('FCRegular', 7.5); canvas.drawString(74, top - 19.5, sub)
        canvas.setStrokeColor(colors.HexColor('#DFE3EA')); canvas.setLineWidth(.6); canvas.line(45, top - 30, A4[0] - 45, top - 30)
        canvas.setFont('FCRegular',8);canvas.setFillColor(colors.HexColor(INK2))
        canvas.drawString(45,24,'FormCheck  ·  '+bi('analysis ','analiz ')+str(meta.get('version') or '0.6'))
        canvas.drawRightString(A4[0]-45,24,str(doc.page))
    SimpleDocTemplate(str(path),pagesize=A4,rightMargin=45,leftMargin=45,topMargin=78,bottomMargin=40,title=title + ' · FormCheck').build(story,onFirstPage=footer,onLaterPages=footer)
