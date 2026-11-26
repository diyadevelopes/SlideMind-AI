"""Deterministic, rule/score-based layout selection and element placement on a 1280x720 canvas."""
import re
import uuid

W, H = 1280, 720
LAYOUTS = ["title", "agenda", "text", "image_text", "full_image", "two_column", "comparison", "timeline", "process", "chart", "diagram", "statistics", "equation", "conclusion", "references"]
COMPARE_RE = re.compile(r"\b(vs\.?|versus|compared (to|with)|whereas|in contrast|on the other hand|advantages?|disadvantages?|pros|cons|differ(s|ence)?)\b", re.I)
SEQ_RE = re.compile(r"\b(first(ly)?|second(ly)?|then|next|finally|step \d|stage|phase|afterwards|subsequently|followed by)\b", re.I)
ARCH_RE = re.compile(r"\b(architecture|layer|component|module|pipeline|framework|system design|workflow|consists of)\b", re.I)
DEF_RE = re.compile(r"\b(is defined as|refers to|is a|is an|means)\b", re.I)


def features(plan: dict) -> dict:
    text = plan.get("segment_text", "")
    words = len(text.split())
    return {"words": words, "bullets": len(plan.get("bullets", [])), "numeric": len(plan.get("numeric", [])),
            "years": len(plan.get("years", [])), "compare": len(COMPARE_RE.findall(text)), "sequence": len(SEQ_RE.findall(text)),
            "timeline_events": len(plan.get("timeline_events", [])),
            "architecture": len(ARCH_RE.findall(text)), "definition": len(DEF_RE.findall(text)), "equations": len(plan.get("equations", [])),
            "has_image": bool(plan.get("image"))}


def score_layouts(f: dict, allow: dict) -> dict:
    s = {"text": 1.0, "two_column": 0.0, "image_text": 0.0, "full_image": 0.0}
    s["two_column"] = 1.2 if f["bullets"] >= 5 and f["words"] > 220 else 0.2
    if f["has_image"]:
        s["image_text"] = 1.6 + (0.4 if f["definition"] else 0) - (0.5 if f["bullets"] > 5 else 0)
        s["full_image"] = 1.3 if f["bullets"] <= 2 and f["words"] < 90 else 0
    if allow.get("charts", True) and f["numeric"] >= 3:
        s["chart"] = 2.2 + 0.1 * min(5, f["numeric"])
    if allow.get("charts", True) and 1 <= f["numeric"] <= 2:
        s["statistics"] = 1.5
    if allow.get("diagrams", True):
        if f["timeline_events"] >= 2:
            # Structured events are much stronger evidence than isolated years.
            s["timeline"] = 2.8 + 0.15 * min(5, f["timeline_events"])

        elif f["years"] >= 3:
            # Old behaviour remains as fallback.
            s["timeline"] = 1.7 + 0.1 * min(4, f["years"])
        if f["sequence"] >= 2:
            s["process"] = 1.7 + 0.15 * min(4, f["sequence"])
        if f["architecture"] >= 2:
            s["diagram"] = 1.65 + 0.1 * min(4, f["architecture"])
    if f["compare"] >= 2:
        s["comparison"] = 1.8 + 0.1 * min(4, f["compare"])
    if allow.get("equations", True) and f["equations"]:
        s["equation"] = 1.75
    return s


def select_layout(plan: dict, allow: dict) -> tuple:
    # Fixed structural slides
    if plan["kind"] in ("title", "agenda", "conclusion", "references"):
        return plan["kind"], {plan["kind"]: 1.0}

    # Summary slides
    if plan["kind"] == "summary":
        if len(plan.get("bullets", [])) > 4:
            return "two_column", {"two_column": 1.0}
        return "text", {"text": 1.0}

    # Extract features and calculate normal layout scores
    f = features(plan)
    sc = score_layouts(f, allow)

    doc_type = plan.get("document_type", "general")
    intent = plan.get("slide_intent", "inform")

    # ---------------------------------------------------------
    # STORY / NARRATIVE
    # ---------------------------------------------------------
    if doc_type == "story" or intent == "narrative":
        # Strongly prefer visual layouts when an image exists
        if f.get("has_image"):
            sc["full_image"] = max(
                sc.get("full_image", 0),
                3.2
            )

            sc["image_text"] = max(
                sc.get("image_text", 0),
                2.8
            )

        # Reduce corporate / analytical layouts for stories
        if "chart" in sc:
            sc["chart"] *= 0.25

        if "statistics" in sc:
            sc["statistics"] *= 0.25

        if "two_column" in sc:
            sc["two_column"] *= 0.5

    # ---------------------------------------------------------
    # RESUME / CAREER TIMELINE
    # ---------------------------------------------------------
    if intent == "career_timeline":
        events = plan.get("timeline_events", [])

        if len(events) >= 2:
            sc["timeline"] = max(
                sc.get("timeline", 0),
                3.4
            )

    # ---------------------------------------------------------
    # RESEARCH / TECHNICAL DOCUMENT
    # ---------------------------------------------------------
    if doc_type == "research":
        # Numerical information should favour charts
        if f.get("numeric", 0) >= 3:
            sc["chart"] = max(
                sc.get("chart", 0),
                2.4
            )

        # Architecture/process content should favour diagrams
        if (
            f.get("architecture", 0) > 0
            or f.get("sequence", 0) >= 2
        ):
            sc["diagram"] = max(
                sc.get("diagram", 0),
                2.4
            )

    # ---------------------------------------------------------
    # SAFETY FALLBACK
    # There must always be at least one possible layout.
    # ---------------------------------------------------------
    if not sc:
        sc = {"text": 1.0}

    # Remove any invalid scores
    clean_scores = {}

    for layout_name, score in sc.items():
        try:
            clean_scores[layout_name] = float(score)
        except (TypeError, ValueError):
            continue

    if not clean_scores:
        clean_scores = {"text": 1.0}

    sc = clean_scores

    # ---------------------------------------------------------
    # SELECT WINNER
    # IMPORTANT: this is OUTSIDE all the if statements.
    # ---------------------------------------------------------
    best = max(
        sorted(sc),
        key=lambda k: sc[k]
    )

    return best, {
        k: round(v, 3)
        for k, v in sc.items()
    }

def _el(etype, x, y, w, h, **kw):
    return {"id": f"el_{uuid.uuid4().hex[:8]}", "type": etype, "x": x, "y": y, "w": w, "h": h, "z": kw.pop("z", 1), "style": kw.pop("style", {}), **kw}


def _txt(content, x, y, w, h, t, size=24, color=None, bold=False, font=None, lst=False, align="left", z=2, role="body"):
    return _el("text", x, y, w, h, content=content, role=role, z=z, style={"fontSize": size, "color": color or t["body"], "bold": bold, "italic": False, "underline": False,
                                                                       "align": align, "fontFamily": font or t["body_font"], "lineHeight": 1.35, "list": lst})


def _fit_size(lines, w, h, base):
    chars = sum(len(l) for l in lines) + 1
    size = base
    while size > 14:
        per_line = w / (size * 0.52)
        rows = sum(max(1, -(-len(l) // int(per_line))) for l in lines)
        if rows * size * 1.45 <= h:
            break
        size -= 1
    return size


def _short(s, n=6):
    w = re.sub(r"[^\w\s\-%]", "", s).split()
    return " ".join(w[:n])


def build_elements(slide: dict, layout: str, t: dict) -> list:
    bullets = [b["text"] for b in slide.get("bullets", [])]
    title = slide.get("title", "")
    els = []
    head = lambda y=48, w=1152, size=40: _txt(title, 64, y, w, 84, t, size, t["heading"], True, t["heading_font"], role="title", z=3)
    bar = _el("shape", 64, 136, 96, 6, shape="rect", z=2, style={"fill": t["accent"]})
    if layout == "title":
        els += [_el("shape", 0, 0, 24, H, shape="rect", style={"fill": t["accent"]}),
                _txt(title, 120, 230, 1040, 150, t, 56, t["heading"], True, t["heading_font"], role="title", z=3),
                _txt(slide.get("subtitle", ""), 120, 400, 1040, 60, t, 24, t["body"], role="subtitle")]
        if slide.get("image"):
            els.append(_el("image", 860, 120, 360, 480, z=1, **slide["image"]))
            els[1]["w"], els[2]["w"] = 700, 700
        return els
    if layout == "full_image" and slide.get("image"):
        els += [_el("image", 0, 0, W, H, z=0, **slide["image"]), _el("shape", 64, 400, 820, 260, shape="rect", z=1, style={"fill": t["bg"], "opacity": 0.92, "radius": 16}),
                _txt(title, 96, 420, 760, 80, t, 36, t["heading"], True, t["heading_font"], role="title", z=3),
                _txt("\n".join(bullets[:2]), 96, 505, 760, 140, t, 20, lst=True)]
        return els
    els += [head(), bar]
    body_y, body_h = 170, 500
    if layout in ("text", "agenda", "references", "conclusion"):
        size = 18 if layout == "references" else 26
        if layout == "conclusion" and slide.get("takeaway"):
            els.append(_el("shape", 64, body_y, 1152, 110, shape="rect", z=1, style={"fill": t["surface"], "radius": 16}))
            els.append(_txt(slide["takeaway"], 96, body_y + 18, 1090, 80, t, _fit_size([slide["takeaway"]], 1090, 80, 24), t["heading"], True, role="takeaway", z=2))
            body_y, body_h = 310, 360
        els.append(_txt("\n".join(bullets), 64, body_y, 1152, body_h, t, _fit_size(bullets, 1152, body_h, size), lst=True))
    elif layout == "two_column":
        half = (len(bullets) + 1) // 2
        for i, part in enumerate((bullets[:half], bullets[half:])):
            els.append(_txt("\n".join(part), 64 + i * 600, body_y, 552, body_h, t, _fit_size(part, 552, body_h, 22), lst=True))
    elif layout in ("image_text", "full_image"):
        els.append(_txt("\n".join(bullets), 64, body_y, 640, body_h, t, _fit_size(bullets, 640, body_h, 24), lst=True))
        if slide.get("image"):
            els.append(_el("image", 744, 170, 472, 472, **slide["image"]))
    elif layout == "comparison":
        half = (len(bullets) + 1) // 2
        for i, part in enumerate((bullets[:half], bullets[half:])):
            x = 64 + i * 600
            els.append(_el("shape", x, body_y, 552, body_h, shape="rect", z=1, style={"fill": t["surface"], "radius": 16}))
            els.append(_txt("\n".join(part), x + 24, body_y + 24, 504, body_h - 48, t, _fit_size(part, 504, body_h - 48, 21), lst=True))
    elif layout in ("chart", "statistics"):
        data = slide.get("chart", {}).get("data", [])
        if layout == "statistics":
            for i, d in enumerate(data[:3]):
                x = 64 + i * 390
                els.append(_el("shape", x, body_y, 360, 200, shape="rect", z=1, style={"fill": t["surface"], "radius": 16}))
                els.append(_txt(f"{d['value']:g}{d.get('unit') or ''}", x + 24, body_y + 24, 312, 90, t, 54, t["accent"], True, t["heading_font"], role="stat"))
                els.append(_txt(d["label"], x + 24, body_y + 120, 312, 60, t, 20))
            els.append(_txt("\n".join(bullets), 64, 400, 1152, 270, t, _fit_size(bullets, 1152, 270, 22), lst=True))
        else:
            els.append(_txt("\n".join(bullets), 64, body_y, 520, body_h, t, _fit_size(bullets, 520, body_h, 21), lst=True))
            els.append(_el("chart", 620, 170, 596, 480, chartType=slide["chart"].get("type", "bar"), data=data, caption=slide["chart"].get("caption", ""), style={"color": t["accent"], "color2": t["accent2"]}))
    elif layout in ("timeline", "process", "diagram"):
        nodes = slide.get("diagram", {}).get("nodes") or [_short(b) for b in bullets]
        kind = {"timeline": "timeline", "process": "flowchart", "diagram": "concept"}[layout]
        els.append(_el("diagram", 64, body_y, 1152, 280, kind=kind, nodes=nodes[:6], center=slide.get("diagram", {}).get("center", title),
                       style={"color": t["accent"], "fill": t["surface"], "text": t["heading"]}))
        els.append(_txt("\n".join(bullets[:3]), 64, 470, 1152, 200, t, _fit_size(bullets[:3], 1152, 200, 20), lst=True))
    elif layout == "equation":
        eq = (slide.get("equations") or [""])[0]
        els.append(_el("shape", 64, body_y, 1152, 150, shape="rect", z=1, style={"fill": t["surface"], "radius": 16}))
        els.append(_el("equation", 96, body_y + 25, 1088, 100, latex=eq, style={"color": t["heading"], "fontSize": 34}))
        els.append(_txt("\n".join(bullets), 64, 350, 1152, 320, t, _fit_size(bullets, 1152, 320, 22), lst=True))
    if slide.get("video_url"):
        els.append(_el("video", 64, 640, 400, 40, url=slide["video_url"], z=4))
    return els


def build_chart(plan: dict):
    data = plan.get("numeric", [])[:8]
    if not data:
        return None
    units = {d["unit"] for d in data}
    ctype = "pie" if units == {"%"} and 2 <= len(data) <= 6 and 95 <= sum(d["value"] for d in data) <= 105 else ("line" if plan.get("years") and len(data) >= 4 else "bar")
    return {"type": ctype, "data": data, "caption": "Values extracted verbatim from the source document", "source": "document"}


def build_diagram(plan: dict, layout: str):
    # ---------------------------------------------------------
    # TIMELINE
    # Prefer semantically structured timeline events.
    # Fall back to the old year-based logic for older plans.
    # ---------------------------------------------------------
    if layout == "timeline":
        events = plan.get("timeline_events", [])

        if events:
            nodes = []

            for event in events[:6]:
                date = event.get("date", "").strip()
                title = event.get("title", "").strip()
                description = event.get("description", "").strip()

                # Main timeline node:
                # 2024-2025
                # Software Engineering Intern
                label_parts = []

                if date:
                    label_parts.append(date)

                if title:
                    label_parts.append(title)

                # Add a short description only when useful.
                if description:
                    label_parts.append(_short(description, 8))

                label = "\n".join(label_parts)

                if label:
                    nodes.append(label)

            # If semantic extraction produced usable nodes,
            # return them along with structured event data.
            if nodes:
                return {
                    "nodes": nodes,
                    "events": events[:6]
                }

        # -----------------------------------------------------
        # FALLBACK:
        # Preserve the old behaviour if semantic timeline
        # events were not generated.
        # -----------------------------------------------------
        ys = plan.get("years", [])[:6]
        nodes = []

        for y in ys:
            segment_text = plan.get("segment_text", "")

            m = re.search(
                rf"[^.]*\b{re.escape(str(y))}\b[^.]*",
                segment_text
            )

            if m:
                surrounding_text = m.group(0).replace(str(y), "")
                surrounding_text = _short(surrounding_text, 5)

                if surrounding_text:
                    nodes.append(f"{y}\n{surrounding_text}")
                else:
                    nodes.append(str(y))
            else:
                nodes.append(str(y))

        return {"nodes": nodes}

    # ---------------------------------------------------------
    # PROCESS
    # ---------------------------------------------------------
    if layout == "process":
        steps = [
            s
            for s in re.split(
                r"(?<=[.!?])\s+",
                plan.get("segment_text", "")
            )
            if SEQ_RE.search(s)
        ]

        if len(steps) >= 3:
            return {
                "nodes": [
                    _short(
                        SEQ_RE.sub("", s).strip(" ,;:"),
                        5
                    ).capitalize()
                    for s in steps
                ][:6]
            }

    # ---------------------------------------------------------
    # CONCEPT / RELATIONSHIP DIAGRAM
    # ---------------------------------------------------------
    if layout == "diagram" and len(plan.get("keywords", [])) >= 3:
        return {
            "nodes": [
                k.title()
                for k in plan["keywords"][:6]
            ],
            "center": plan["title"]
        }

    # ---------------------------------------------------------
    # GENERIC FALLBACK DIAGRAM
    # ---------------------------------------------------------
    keywords = plan.get("keywords", [])

    if keywords:
        center = keywords[0]
    else:
        center = plan["title"]

    return {
        "nodes": [
            _short(b["text"])
            for b in plan.get("bullets", [])
        ][:6],
        "center": center
    }