"""Higher-level semantic structure extraction for presentation planning."""

import re

YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
DATE_RANGE_RE = re.compile(
    r"\b((?:19|20)\d{2})\s*(?:-|–|—|to)\s*((?:19|20)\d{2}|present|current)\b",
    re.I,
)

ROLE_WORDS = re.compile(
    r"\b("
    r"intern|internship|engineer|developer|analyst|manager|researcher|"
    r"assistant|associate|consultant|lead|president|member|founder|"
    r"project|experience|education|university|college|school|"
    r"bachelor|master|b\.?tech|m\.?tech"
    r")\b",
    re.I,
)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip(" \t\r\n-–—•")


def detect_document_type(text: str, blocks=None) -> str:
    """
    Lightweight deterministic document classifier.
    LLM classification can be layered above this later.
    """
    low = text.lower()

    resume_score = sum(
        1 for x in [
            "experience", "education", "skills", "projects",
            "internship", "linkedin", "github", "resume"
        ]
        if x in low
    )

    research_score = sum(
        1 for x in [
            "abstract", "methodology", "related work",
            "references", "bibliography", "results",
            "conclusion", "figure", "table"
        ]
        if x in low
    )

    story_score = sum(
        1 for x in [
            "chapter", "once upon", "whispered", "said ",
            "story", "the end"
        ]
        if x in low
    )

    if research_score >= 4:
        return "research"
    if resume_score >= 3:
        return "resume"
    if story_score >= 3:
        return "story"

    return "general"


def _candidate_lines(text: str):
    """
    Preserve line boundaries when possible because resumes often put:
    TITLE                         DATE
    DESCRIPTION
    """
    raw = re.split(r"[\r\n]+", text or "")
    lines = [_clean(x) for x in raw if _clean(x)]

    # PDF extraction sometimes destroys line breaks.
    if len(lines) <= 2:
        lines = [
            _clean(x)
            for x in re.split(r"(?<=[.!?])\s+", text or "")
            if _clean(x)
        ]

    return lines


def extract_timeline_events(text: str, max_events=6):
    """
    Convert temporal text into structured events:
        date -> title -> description

    Much better than treating years themselves as timeline nodes.
    """
    lines = _candidate_lines(text)
    events = []
    used = set()

    for i, line in enumerate(lines):
        years = YEAR_RE.findall(line)
        date_range = DATE_RANGE_RE.search(line)

        if not years and not date_range:
            continue

        if date_range:
            date = f"{date_range.group(1)}–{date_range.group(2)}"
        elif len(years) >= 2:
            date = f"{years[0]}–{years[1]}"
        else:
            date = years[0]

        # Remove temporal text from the current line.
        without_date = DATE_RANGE_RE.sub("", line)
        without_date = YEAR_RE.sub("", without_date)
        without_date = _clean(without_date)

        title = ""
        description = ""

        # Best case: title and date were on the same extracted line.
        if without_date and len(without_date) <= 120:
            title = without_date

        # Resume PDFs frequently put the role/project immediately before date.
        if not title:
            for j in range(i - 1, max(-1, i - 4), -1):
                candidate = lines[j]

                if YEAR_RE.search(candidate):
                    continue

                if 2 <= len(candidate.split()) <= 16:
                    title = candidate
                    break

        # If next line looks more like a role/project heading, prefer it.
        if (not title or len(title.split()) > 16) and i + 1 < len(lines):
            candidate = lines[i + 1]
            if not YEAR_RE.search(candidate) and len(candidate.split()) <= 16:
                title = candidate

        # Find useful explanatory text around the event.
        desc_candidates = []

        for j in range(max(0, i - 2), min(len(lines), i + 4)):
            if j == i:
                continue

            candidate = lines[j]

            if candidate == title:
                continue
            if YEAR_RE.search(candidate):
                continue
            if len(candidate.split()) < 4:
                continue

            desc_candidates.append(candidate)

        if desc_candidates:
            description = desc_candidates[0]

        # Don't create meaningless date-only events if we can avoid it.
        if not title:
            title = "Milestone"

        key = (date.lower(), title.lower())
        if key in used:
            continue

        used.add(key)

        events.append({
            "date": date,
            "title": title[:100],
            "description": description[:180],
        })

        if len(events) >= max_events:
            break

    return events


def enrich_plan(plan: dict, document_type: str) -> dict:
    """
    Adds semantic information without changing the existing plan schema.
    Existing pipeline remains backwards-compatible.
    """
    text = plan.get("segment_text", "")

    plan["document_type"] = document_type

    events = extract_timeline_events(text)

    if events:
        plan["timeline_events"] = events

    if document_type == "resume" and len(events) >= 2:
        plan["slide_intent"] = "career_timeline"
    elif document_type == "story":
        plan["slide_intent"] = "narrative"
    elif document_type == "research":
        plan["slide_intent"] = "technical_explanation"
    else:
        plan["slide_intent"] = "inform"

    return plan
