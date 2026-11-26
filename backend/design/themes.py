"""Theme library, controlled colour-palette generator and typography rules."""
import colorsys
import hashlib

THEMES = {
    "modern_minimal": {"name": "Modern Minimal", "bg": "#FFFFFF", "surface": "#F4F5F9", "heading": "#0F172A", "body": "#334155", "accent": "#4F46E5", "accent2": "#A5B4FC", "heading_font": "Plus Jakarta Sans", "body_font": "Inter", "transition": "fade", "image_style": "clean minimal flat illustration, soft neutral background"},
    "corporate": {"name": "Corporate Professional", "bg": "#FFFFFF", "surface": "#EEF2F7", "heading": "#0B2545", "body": "#2B3A4F", "accent": "#1D4ED8", "accent2": "#93C5FD", "heading_font": "Montserrat", "body_font": "Open Sans", "transition": "slide", "image_style": "professional corporate photography, natural light"},
    "academic": {"name": "Academic Research", "bg": "#FDFCF8", "surface": "#F1EEE4", "heading": "#1F2937", "body": "#374151", "accent": "#7C2D12", "accent2": "#FDBA74", "heading_font": "Merriweather", "body_font": "Source Sans 3", "transition": "fade", "image_style": "scholarly diagram style illustration, muted palette"},
    "seminar": {"name": "University Seminar", "bg": "#F8F9FC", "surface": "#E9EDF7", "heading": "#1E1B4B", "body": "#3F3F5A", "accent": "#6D28D9", "accent2": "#C4B5FD", "heading_font": "Plus Jakarta Sans", "body_font": "Plus Jakarta Sans", "transition": "fade", "image_style": "educational illustration, clean vector"},
    "creative": {"name": "Creative Gradient", "bg": "#FFF7F2", "surface": "#FFE8DA", "heading": "#3B0764", "body": "#4A3B52", "accent": "#DB2777", "accent2": "#F9A8D4", "heading_font": "Poppins", "body_font": "Nunito", "transition": "zoom", "image_style": "vibrant creative illustration, bold shapes"},
    "dark_pro": {"name": "Dark Professional", "bg": "#0F1117", "surface": "#1E2230", "heading": "#F8FAFC", "body": "#CBD5E1", "accent": "#818CF8", "accent2": "#4F46E5", "heading_font": "Plus Jakarta Sans", "body_font": "Inter", "transition": "fade", "image_style": "dark moody cinematic render, indigo accents"},
    "technology": {"name": "Technology and AI", "bg": "#0A0F1F", "surface": "#141B33", "heading": "#E0E7FF", "body": "#A5B4FC", "accent": "#22D3EE", "accent2": "#6366F1", "heading_font": "Space Grotesk", "body_font": "IBM Plex Sans", "transition": "slide", "image_style": "futuristic technology render, neon cyan and indigo"},
    "pitch": {"name": "Business Pitch Deck", "bg": "#FFFFFF", "surface": "#F0FDF4", "heading": "#052E16", "body": "#1F3B2C", "accent": "#059669", "accent2": "#6EE7B7", "heading_font": "Manrope", "body_font": "Manrope", "transition": "slide", "image_style": "modern startup photography, bright and optimistic"},
    "scientific": {"name": "Scientific Research", "bg": "#F7FAFC", "surface": "#E6F0F5", "heading": "#0C2D48", "body": "#2E4A62", "accent": "#0E7490", "accent2": "#67E8F9", "heading_font": "IBM Plex Sans", "body_font": "IBM Plex Sans", "transition": "fade", "image_style": "scientific illustration, precise and clean, laboratory aesthetic"},
    "educational": {"name": "Educational", "bg": "#FFFDF5", "surface": "#FEF3C7", "heading": "#1E3A8A", "body": "#334155", "accent": "#F59E0B", "accent2": "#FCD34D", "heading_font": "Nunito", "body_font": "Nunito", "transition": "zoom", "image_style": "friendly colourful educational illustration"},
}
THEME_ALIASES = {"academic_research": "academic", "minimalist": "modern_minimal", "dark_technology": "technology", "modern_professional": "corporate"}


def _lum(hexc):
    r, g, b = [int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    la, lb = _lum(a), _lum(b)
    return round((max(la, lb) + 0.05) / (min(la, lb) + 0.05), 2)


def _hex(r, g, b):
    return "#{:02X}{:02X}{:02X}".format(int(r * 255), int(g * 255), int(b * 255))


def palette(theme_key: str, topic: str) -> dict:
    """Controlled generator: rotate the theme accent hue by a topic-derived offset (±18°) and enforce WCAG contrast."""
    t = dict(THEMES[theme_key])
    off = (int(hashlib.md5((topic or "").lower().encode()).hexdigest(), 16) % 37 - 18) / 360
    r, g, b = [int(t["accent"][i:i + 2], 16) / 255 for i in (1, 3, 5)]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    acc = _hex(*colorsys.hls_to_rgb((h + off) % 1, l, s))
    for _ in range(10):
        if contrast(acc, t["bg"]) >= 3.0:
            break
        h2, l2, s2 = colorsys.rgb_to_hls(*[int(acc[i:i + 2], 16) / 255 for i in (1, 3, 5)])
        l2 = l2 - 0.06 if _lum(t["bg"]) > 0.5 else l2 + 0.06
        acc = _hex(*colorsys.hls_to_rgb(h2, max(0, min(1, l2)), s2))
    comp = _hex(*colorsys.hls_to_rgb((h + off + 0.5) % 1, min(0.9, l + 0.2), s * 0.6))
    t.update({"accent": acc, "complement": comp, "key": theme_key, "contrast_body": contrast(t["body"], t["bg"]), "contrast_accent": contrast(acc, t["bg"])})
    return t


def resolve_theme(key: str) -> str:
    key = THEME_ALIASES.get(key, key)
    return key if key in THEMES else "modern_minimal"
