"""Export engine: editable PPTX (native text, shapes, charts), PDF (vector) and standalone HTML."""
import base64
import html
import io
import json
from core.storage import get_object
from core.db import db

PX = 9525  # EMU per canvas pixel (1280px = 13.333in)


def _rgb(hexc, default="000000"):
    from pptx.dml.color import RGBColor
    h = (hexc or f"#{default}").lstrip("#")
    if len(h) != 6:
        h = default
    return RGBColor.from_string(h.upper())


async def load_images(slides):
    out = {}
    for s in slides:
        for e in s["elements"]:
            aid = e.get("asset_id")
            if e["type"] == "image" and aid and aid not in out:
                a = await db.media_assets.find_one({"asset_id": aid, "is_deleted": False}, {"_id": 0})
                if a:
                    try:
                        data, _ = await get_object(a["storage_path"])
                        out[aid] = (data, a["content_type"])
                    except Exception:
                        pass
    return out


def _sorted(els):
    return sorted(els, key=lambda e: e.get("z", 1))


def _fallback_pdf(pres) -> bytes:
    from fpdf import FPDF
    pdf = FPDF(orientation="L", unit="pt", format=(720, 1280))
    pdf.set_auto_page_break(False)
    for s in pres["slides"]:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 28)
        title = (s.get("title") or "").encode("latin-1", "replace").decode("latin-1")
        pdf.set_xy(60, 50)
        pdf.multi_cell(1160, 36, title)
        pdf.set_font("Helvetica", "", 18)
        y = 140
        for b in s.get("bullets", []):
            txt = ("- " + (b.get("text") or "")).encode("latin-1", "replace").decode("latin-1")
            pdf.set_xy(70, y)
            pdf.multi_cell(1100, 26, txt)
            y += 56
    out = pdf.output(dest="S")
    return out.encode("latin-1") if isinstance(out, str) else bytes(out)


def _fallback_pptx(pres) -> bytes:
    import zipfile
    buf = io.BytesIO()
    slides = pres.get("slides", [])
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        overrides = "".join(
            f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
            for i in range(1, len(slides) + 1)
        )
        zf.writestr("[Content_Types].xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>{overrides}</Types>')
        zf.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/></Relationships>')
        s_rels = "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>' for i in range(1, len(slides) + 1))
        zf.writestr("ppt/_rels/presentation.xml.rels", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{s_rels}</Relationships>')
        s_ids = "".join(f'<p:sldId id="{255+i}" r:id="rId{i}"/>' for i in range(1, len(slides) + 1))
        zf.writestr("ppt/presentation.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldIdLst>{s_ids}</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/></p:presentation>')
        for i, s in enumerate(slides, start=1):
            paras = f'<a:p><a:r><a:t>{html.escape(s.get("title") or "")}</a:t></a:r></a:p>' + "".join(
                f'<a:p><a:r><a:t>• {html.escape(b.get("text") or "")}</a:t></a:r></a:p>' for b in s.get("bullets", [])
            )
            zf.writestr(f"ppt/slides/slide{i}.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/><p:sp><p:nvSpPr><p:cNvPr id="2" name="Text"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/>{paras}</p:txBody></p:sp></p:spTree></p:cSld></p:sld>')
    return buf.getvalue()


def to_pptx(pres, images) -> bytes:
    try:
        from pptx import Presentation
    except ImportError:
        return _fallback_pptx(pres)
    from pptx.util import Emu, Pt
    from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
    from pptx.enum.text import PP_ALIGN
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    t = pres["theme_data"]
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(1280 * PX), Emu(720 * PX)
    blank = prs.slide_layouts[6]
    align = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT, "justify": PP_ALIGN.JUSTIFY}
    for s in pres["slides"]:
        sl = prs.slides.add_slide(blank)
        sl.background.fill.solid()
        sl.background.fill.fore_color.rgb = _rgb(s.get("background") or t["bg"])
        for e in _sorted(s["elements"]):
            x, y, w, h = Emu(int(e["x"] * PX)), Emu(int(e["y"] * PX)), Emu(int(e["w"] * PX)), Emu(int(e["h"] * PX))
            st = e.get("style", {})
            if e["type"] == "text":
                tb = sl.shapes.add_textbox(x, y, w, h)
                tf = tb.text_frame
                tf.word_wrap = True
                for i, line in enumerate((e.get("content") or "").split("\n")):
                    p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                    r = p.add_run()
                    r.text = ("• " if st.get("list") and line.strip() else "") + line
                    f = r.font
                    f.size, f.bold, f.italic, f.underline = Pt(st.get("fontSize", 20) * 0.75), st.get("bold"), st.get("italic"), st.get("underline")
                    f.name = st.get("fontFamily")
                    f.color.rgb = _rgb(st.get("color"))
                    p.alignment = align.get(st.get("align", "left"))
                    p.line_spacing = st.get("lineHeight", 1.35) * 0.85
            elif e["type"] == "shape":
                shp = sl.shapes.add_shape(MSO_SHAPE.OVAL if e.get("shape") == "ellipse" else (MSO_SHAPE.ROUNDED_RECTANGLE if st.get("radius") else MSO_SHAPE.RECTANGLE), x, y, w, h)
                shp.fill.solid()
                shp.fill.fore_color.rgb = _rgb(st.get("fill"), "4F46E5")
                shp.line.fill.background()
            elif e["type"] == "image" and e.get("asset_id") in images:
                pic = sl.shapes.add_picture(io.BytesIO(images[e["asset_id"]][0]), x, y, w, h)
                if e.get("alt"):
                    pic._element.nvPicPr.cNvPr.set("descr", e["alt"])
            elif e["type"] == "chart" and e.get("data"):
                cd = CategoryChartData()
                cd.categories = [d["label"] for d in e["data"]]
                cd.add_series("Value", [d["value"] for d in e["data"]])
                kind = {"pie": XL_CHART_TYPE.PIE, "doughnut": XL_CHART_TYPE.DOUGHNUT, "line": XL_CHART_TYPE.LINE_MARKERS}.get(e.get("chartType"), XL_CHART_TYPE.COLUMN_CLUSTERED)
                ch = sl.shapes.add_chart(kind, x, y, w, h, cd).chart
                ch.has_legend = kind in (XL_CHART_TYPE.PIE, XL_CHART_TYPE.DOUGHNUT)
            elif e["type"] == "diagram":
                nodes = e.get("nodes", [])[:6] or ["—"]
                n = len(nodes)
                bw = (e["w"] - (n - 1) * 24) / n
                for i, label in enumerate(nodes):
                    bx = e["x"] + i * (bw + 24)
                    shp = sl.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Emu(int(bx * PX)), Emu(int((e["y"] + 60) * PX)), Emu(int(bw * PX)), Emu(int(150 * PX)))
                    shp.fill.solid()
                    shp.fill.fore_color.rgb = _rgb(st.get("fill"), "EEF2FF")
                    shp.line.color.rgb = _rgb(st.get("color"), "4F46E5")
                    shp.text_frame.word_wrap = True
                    shp.text_frame.text = label
                    for p in shp.text_frame.paragraphs:
                        for r in p.runs:
                            r.font.size, r.font.color.rgb = Pt(12), _rgb(st.get("text"), "0F172A")
                    if i < n - 1:
                        cx = bx + bw
                        c = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Emu(int(cx * PX)), Emu(int((e["y"] + 135) * PX)), Emu(int((cx + 24) * PX)), Emu(int((e["y"] + 135) * PX)))
                        c.line.color.rgb = _rgb(st.get("color"), "4F46E5")
            elif e["type"] == "equation":
                tb = sl.shapes.add_textbox(x, y, w, h)
                tb.text_frame.text = e.get("latex", "")
                tb.text_frame.paragraphs[0].runs[0].font.size = Pt(24)
                tb.text_frame.paragraphs[0].runs[0].font.name = "Cambria Math"
            elif e["type"] == "video" and e.get("url"):
                tb = sl.shapes.add_textbox(x, y, w, h)
                r = tb.text_frame.paragraphs[0].add_run()
                r.text = "▶ Watch video"
                r.hyperlink.address = e["url"]
        if s.get("notes"):
            sl.notes_slide.notes_text_frame.text = s["notes"]
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def to_pdf(pres, images) -> bytes:
    try:
        from reportlab.pdfgen import canvas
    except ImportError:
        return _fallback_pdf(pres)
    from reportlab.lib.colors import HexColor
    from reportlab.lib.utils import ImageReader, simpleSplit
    t = pres["theme_data"]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(1280, 720))
    c.setTitle(pres.get("title", "Presentation"))
    col = lambda h, d="#000000": HexColor(h if h and len(h) == 7 else d)
    for s in pres["slides"]:
        c.setFillColor(col(s.get("background") or t["bg"]))
        c.rect(0, 0, 1280, 720, stroke=0, fill=1)
        for e in _sorted(s["elements"]):
            st = e.get("style", {})
            X, Y = e["x"], 720 - e["y"] - e["h"]
            if e["type"] == "shape":
                c.setFillColor(col(st.get("fill"), "#4F46E5"))
                if e.get("shape") == "ellipse":
                    c.ellipse(X, Y, X + e["w"], Y + e["h"], stroke=0, fill=1)
                else:
                    c.roundRect(X, Y, e["w"], e["h"], st.get("radius", 0) or 0, stroke=0, fill=1)
            elif e["type"] == "text":
                size = st.get("fontSize", 20)
                font = "Helvetica-Bold" if st.get("bold") else "Helvetica"
                c.setFont(font, size)
                c.setFillColor(col(st.get("color"), "#111111"))
                yy = 720 - e["y"] - size
                for line in (e.get("content") or "").split("\n"):
                    text = ("• " if st.get("list") and line.strip() else "") + line
                    for sub in simpleSplit(text, font, size, e["w"]) or [""]:
                        if yy < 720 - e["y"] - e["h"] - size:
                            break
                        xx = X + (e["w"] - c.stringWidth(sub, font, size)) / 2 if st.get("align") == "center" else X
                        c.drawString(xx, yy, sub)
                        yy -= size * st.get("lineHeight", 1.35)
            elif e["type"] == "image" and e.get("asset_id") in images:
                try:
                    c.drawImage(ImageReader(io.BytesIO(images[e["asset_id"]][0])), X, Y, e["w"], e["h"], preserveAspectRatio=True, anchor="c")
                except Exception:
                    pass
            elif e["type"] == "chart" and e.get("data"):
                data = e["data"]
                mx = max(d["value"] for d in data) or 1
                bw = e["w"] / len(data)
                c.setFont("Helvetica", 11)
                for i, d in enumerate(data):
                    bh = (e["h"] - 60) * d["value"] / mx
                    c.setFillColor(col(st.get("color"), "#4F46E5"))
                    c.rect(X + i * bw + 8, Y + 40, bw - 16, bh, stroke=0, fill=1)
                    c.setFillColor(col(t["body"]))
                    c.drawCentredString(X + i * bw + bw / 2, Y + 24, d["label"][:16])
                    c.drawCentredString(X + i * bw + bw / 2, Y + 44 + bh, f"{d['value']:g}{d.get('unit') or ''}")
            elif e["type"] == "diagram":
                nodes = e.get("nodes", [])[:6] or ["—"]
                n = len(nodes)
                bw = (e["w"] - (n - 1) * 24) / n
                for i, label in enumerate(nodes):
                    bx = X + i * (bw + 24)
                    c.setFillColor(col(st.get("fill"), "#EEF2FF"))
                    c.setStrokeColor(col(st.get("color"), "#4F46E5"))
                    c.roundRect(bx, Y + 70, bw, 150, 12, stroke=1, fill=1)
                    c.setFillColor(col(st.get("text"), "#0F172A"))
                    c.setFont("Helvetica", 13)
                    for k, sub in enumerate(simpleSplit(label, "Helvetica", 13, bw - 16)[:5]):
                        c.drawCentredString(bx + bw / 2, Y + 180 - k * 17, sub)
                    if i < n - 1:
                        c.line(bx + bw, Y + 145, bx + bw + 24, Y + 145)
            elif e["type"] == "equation":
                c.setFont("Courier", 24)
                c.setFillColor(col(st.get("color")))
                c.drawString(X, Y + e["h"] / 2, e.get("latex", ""))
        c.showPage()
    c.save()
    return buf.getvalue()


def to_html(pres, images) -> str:
    t = pres["theme_data"]
    esc = html.escape

    def el_html(e):
        st = e.get("style", {})
        box = f"position:absolute;left:{e['x']}px;top:{e['y']}px;width:{e['w']}px;height:{e['h']}px;z-index:{e.get('z', 1)};"
        if e["type"] == "text":
            lines = "".join(f"<div>{'&bull; ' if st.get('list') and l.strip() else ''}{esc(l)}</div>" for l in (e.get("content") or "").split("\n"))
            css = f"font-size:{st.get('fontSize', 20)}px;color:{esc(st.get('color', '#111'))};font-weight:{700 if st.get('bold') else 400};font-style:{'italic' if st.get('italic') else 'normal'};text-decoration:{'underline' if st.get('underline') else 'none'};text-align:{esc(st.get('align', 'left'))};line-height:{st.get('lineHeight', 1.35)};font-family:'{esc(st.get('fontFamily', 'sans-serif'))}',sans-serif;overflow:hidden"
            return f'<div style="{box}{css}">{lines}</div>'
        if e["type"] == "shape":
            r = "50%" if e.get("shape") == "ellipse" else f"{st.get('radius', 0)}px"
            return f'<div style="{box}background:{esc(st.get("fill", "#4F46E5"))};border-radius:{r};opacity:{st.get("opacity", 1)}"></div>'
        if e["type"] == "image" and e.get("asset_id") in images:
            data, ct = images[e["asset_id"]]
            return f'<img alt="{esc(e.get("alt", ""))}" src="data:{ct};base64,{base64.b64encode(data).decode()}" style="{box}object-fit:{esc(e.get("fit", "cover"))};border-radius:16px"/>'
        if e["type"] == "chart":
            data = e.get("data", [])
            mx = max([d["value"] for d in data] or [1]) or 1
            bars = "".join(f'<div style="flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:6px"><small>{d["value"]:g}{esc(d.get("unit") or "")}</small><div style="width:70%;height:{int(80 * d["value"] / mx)}%;background:{esc(st.get("color", "#4F46E5"))};border-radius:6px 6px 0 0"></div><small>{esc(d["label"])}</small></div>' for d in data)
            return f'<div style="{box}display:flex;gap:8px;font-family:sans-serif;color:{t["body"]}">{bars}</div>'
        if e["type"] == "diagram":
            nodes = "<span style='align-self:center'>&rarr;</span>".join(f'<div style="flex:1;padding:16px;border:2px solid {esc(st.get("color", "#4F46E5"))};background:{esc(st.get("fill", "#EEF2FF"))};border-radius:14px;display:flex;align-items:center;justify-content:center;text-align:center">{esc(n)}</div>' for n in e.get("nodes", []))
            return f'<div style="{box}display:flex;gap:12px;font-family:sans-serif;color:{esc(st.get("text", "#111"))};font-size:16px;padding-top:60px">{nodes}</div>'
        if e["type"] == "equation":
            return f'<div style="{box}font-family:serif;font-size:30px;color:{esc(st.get("color", "#111"))};display:flex;align-items:center">{esc(e.get("latex", ""))}</div>'
        if e["type"] == "video" and str(e.get("url", "")).startswith("https://"):
            return f'<a href="{esc(e["url"])}" target="_blank" rel="noopener noreferrer" style="{box}font-family:sans-serif;color:{t["accent"]}">&#9654; Watch video</a>'
        return ""

    slides = "".join(f'<section class="s" style="background:{esc(s.get("background") or t["bg"])}">{"".join(el_html(e) for e in _sorted(s["elements"]))}</section>' for s in pres["slides"])
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(pres.get('title', 'Presentation'))}</title>
<style>html,body{{margin:0;height:100%;background:#111;overflow:hidden}}#stage{{position:absolute;left:50%;top:50%;width:1280px;height:720px;transform-origin:center}}.s{{position:absolute;inset:0;display:none;overflow:hidden}}.s.on{{display:block;animation:f .4s}}@keyframes f{{from{{opacity:0}}to{{opacity:1}}}}#c{{position:fixed;bottom:12px;right:16px;color:#fff;font:14px sans-serif;opacity:.7}}</style></head>
<body><div id="stage">{slides}</div><div id="c"></div><script>
var s=document.querySelectorAll('.s'),i=0,st=document.getElementById('stage');function fit(){{var k=Math.min(innerWidth/1280,innerHeight/720);st.style.transform='translate(-50%,-50%) scale('+k+')'}}
function go(n){{i=Math.max(0,Math.min(s.length-1,n));s.forEach(function(x,j){{x.classList.toggle('on',j==i)}});document.getElementById('c').textContent=(i+1)+' / '+s.length}}
addEventListener('keydown',function(e){{if(['ArrowRight','PageDown',' '].includes(e.key))go(i+1);if(['ArrowLeft','PageUp'].includes(e.key))go(i-1)}});addEventListener('click',function(){{go(i+1)}});addEventListener('resize',fit);fit();go(0);
</script></body></html>"""


def validate_pptx(data: bytes) -> dict:
    try:
        from pptx import Presentation
        p = Presentation(io.BytesIO(data))
        return {"valid": True, "slides": len(p.slides)}
    except ImportError:
        import zipfile
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            n = sum(1 for name in zf.namelist() if name.startswith("ppt/slides/slide") and name.endswith(".xml"))
        return {"valid": True, "slides": n}


def validate_pdf(data: bytes) -> dict:
    try:
        import fitz
        d = fitz.open(stream=data, filetype="pdf")
        return {"valid": True, "slides": len(d)}
    except ImportError:
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(data))
        return {"valid": True, "slides": len(r.pages)}
