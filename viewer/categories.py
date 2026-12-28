"""Fine-grained UI / Motion / 3D category taxonomy for E:\\Asset component catalog.

Splits coarse buckets (especially the 56k+ `block` bucket) into 48+ clean,
browsable categories grouped by purpose — computed in memory without mutating
source JSONL shards.
"""

from __future__ import annotations

import re

# Ordered groups displayed in the Asset Studio left sidebar.
CATEGORY_GROUPS: list[tuple[str, list[str]]] = [
    ("Marketing", [
        "hero", "features", "pricing", "cta", "footer", "testimonial",
        "faq", "stats", "logo-cloud", "newsletter", "team", "contact",
        "bento", "comparison", "blog",
    ]),
    ("Navigation", [
        "navbar", "sidebar", "header", "command", "dock",
        "tabs", "breadcrumb", "pagination", "stepper",
    ]),
    ("Data & Apps", [
        "dashboard", "chart", "table", "calendar", "kanban",
        "timeline", "map", "profile", "ai-chat", "checkout",
    ]),
    ("Forms & Actions", [
        "auth", "button", "input", "upload", "editor", "form",
    ]),
    ("Overlays & UI", [
        "modal", "drawer", "popover", "tooltip", "accordion",
        "carousel", "toast", "alert", "card", "badge", "avatar", "skeleton",
    ]),
    ("Motion & 3D", [
        "3d", "shader", "background", "text-effect", "scroll", "cursor", "motion",
    ]),
    ("Media & Code", [
        "media", "code-block", "icon",
    ]),
    ("Foundation", [
        "layout", "primitive", "block",
    ]),
]

# Rules ordered from highest specificity to lowest.
_RULES: list[tuple[str, str]] = [
    ("ai-chat", r"\b(ai[-_]?chat|chat|chatbot|copilot|assistant|prompt|llm|agent|conversation|ai[-_]?input)\b"),
    ("auth", r"\b(login|signin|sign[-_]?in|signup|sign[-_]?up|register|forgot[-_]?password|reset[-_]?password|otp|verify[-_]?email|auth|two[-_]?factor|2fa)\b"),
    ("checkout", r"\b(checkout|cart|payment|billing|invoice|stripe|credit[-_]?card|subscription)\b"),
    ("pricing", r"\b(pricing|price|plans|tiers?)\b"),
    ("hero", r"\b(hero|landing|above[-_]?the[-_]?fold|jumbotron|splash)\b"),
    ("footer", r"\b(footer|site[-_]?footer)\b"),
    ("navbar", r"\b(navbar|nav[-_]?bar|topbar|top[-_]?bar|navigation|mega[-_]?menu|app[-_]?bar|menubar)\b"),
    ("sidebar", r"\b(sidebar|side[-_]?bar|side[-_]?nav|sidenav|app[-_]?sidebar)\b"),
    ("header", r"\b(header|page[-_]?header|section[-_]?header|masthead)\b"),
    ("cta", r"\b(cta|call[-_]?to[-_]?action|get[-_]?started)\b"),
    ("testimonial", r"\b(testimonial|testimonials|reviews?|quotes?|social[-_]?proof|wall[-_]?of[-_]?love)\b"),
    ("faq", r"\b(faq|faqs|frequently[-_]?asked|questions)\b"),
    ("logo-cloud", r"\b(logo[-_]?cloud|logos|brands|trusted[-_]?by|clients|partners)\b"),
    ("newsletter", r"\b(newsletter|subscribe|waitlist|early[-_]?access)\b"),
    ("contact", r"\b(contact|support|help[-_]?center|inquiry)\b"),
    ("team", r"\b(team|members|founders|people|authors)\b"),
    ("blog", r"\b(blog|article|posts?|news|changelog|release[-_]?notes)\b"),
    ("bento", r"\b(bento|bento[-_]?grid|masonry)\b"),
    ("comparison", r"\b(compare|comparison|versus|diff)\b"),
    ("stats", r"\b(stats?|metrics?|kpi|counter|counters|number[-_]?ticker)\b"),
    ("features", r"\b(features?|capability|capabilities|benefits|why[-_]?us|services)\b"),
    ("command", r"\b(command|cmdk|command[-_]?palette|spotlight|search[-_]?bar|search|autocomplete|combobox)\b"),
    ("breadcrumb", r"\b(breadcrumbs?)\b"),
    ("pagination", r"\b(pagination|pager|paginator)\b"),
    ("tabs", r"\b(tabs?|segmented|toggle[-_]?group|pill[-_]?nav)\b"),
    ("stepper", r"\b(stepper|wizard|multi[-_]?step|onboarding|tour)\b"),
    ("dock", r"\b(dock|floating[-_]?dock|mac[-_]?dock|toolbar|action[-_]?bar|bottom[-_]?nav)\b"),
    ("kanban", r"\b(kanban|trello|task[-_]?board|swimlane|drag[-_]?drop|dnd)\b"),
    ("calendar", r"\b(calendar|date[-_]?picker|datepicker|schedule|booking|time[-_]?picker)\b"),
    ("chart", r"\b(charts?|graph|recharts|sparkline|area[-_]?chart|bar[-_]?chart|line[-_]?chart|pie[-_]?chart|radar|heatmap|funnel|gauge)\b"),
    ("map", r"\b(world[-_]?map|globe|leaflet|mapbox|geo|atlas|maps?)\b"),
    ("timeline", r"\b(timeline|roadmap|history|activity[-_]?feed|steps?)\b"),
    ("table", r"\b(tables?|data[-_]?table|datatable|datagrid|spreadsheet)\b"),
    ("dashboard", r"\b(dashboard|overview|admin|analytics|console|portal|workspace|crm|inbox|settings)\b"),
    ("drawer", r"\b(drawer|sheet|slide[-_]?over|slideover|bottom[-_]?sheet|off[-_]?canvas)\b"),
    ("modal", r"\b(modal|dialog|alert[-_]?dialog|lightbox|confirm)\b"),
    ("tooltip", r"\b(tooltips?)\b"),
    ("popover", r"\b(popover|hover[-_]?card|hovercard|context[-_]?menu|dropdown|dropdown[-_]?menu|select|menu)\b"),
    ("accordion", r"\b(accordion|collapse|collapsible|disclosure|expandable)\b"),
    ("carousel", r"\b(carousel|swiper|slideshow|marquee|coverflow)\b"),
    ("toast", r"\b(toast|toaster|snackbar|notifications?|sonner)\b"),
    ("alert", r"\b(alert|callout|banner|announcement|empty[-_]?state|error[-_]?page|404|not[-_]?found)\b"),
    ("code-block", r"\b(code[-_]?block|codeblock|code[-_]?editor|terminal|syntax|snippet|cli|shell)\b"),
    ("editor", r"\b(editor|tiptap|richtext|rich[-_]?text|markdown|wysiwyg|whiteboard)\b"),
    ("upload", r"\b(upload|dropzone|file[-_]?upload|file[-_]?input|attachments?)\b"),
    ("media", r"\b(audio|video|player|gallery|webcam|waveform|music|image[-_]?viewer)\b"),
    ("profile", r"\b(profile|account|user[-_]?card|author[-_]?card|bio|portfolio|resume)\b"),
    ("card", r"\b(cards?|tilt[-_]?card|spotlight[-_]?card|glow[-_]?card|flip[-_]?card|product[-_]?card)\b"),
    ("button", r"\b(buttons?|btn|magnetic[-_]?button|shimmer[-_]?button|icon[-_]?button|fab)\b"),
    ("badge", r"\b(badges?|tags?|chips?|pills?|ribbon)\b"),
    ("avatar", r"\b(avatars?|avatar[-_]?group|initials)\b"),
    ("skeleton", r"\b(skeleton|shimmer|loading|loader|spinner|progress|preloader)\b"),
    ("input", r"\b(inputs?|textarea|textbox|pin[-_]?input|tag[-_]?input|color[-_]?picker|switch|checkbox|radio|slider|rating)\b"),
    ("shader", r"\b(shader|glsl|webgl|fragment|vertex|raymarch|fluid|smoke|plasma|nebula|kaleidoscope)\b"),
    ("3d", r"\b(3d|three|r3f|cube|sphere|torus|gltf|orbit|scene)\b"),
    ("text-effect", r"\b(typewriter|typing|flip[-_]?words|word[-_]?rotate|blur[-_]?fade|scramble|glitch|headline|gradient[-_]?text|sparkles[-_]?text|shiny[-_]?text|text[-_]?effect)\b"),
    ("background", r"\b(background|aurora|beams|dots|grid[-_]?pattern|mesh|gradient|noise|waves|stars|particles|meteor|spotlight|glow|ripple|lamp|vortex)\b"),
    ("cursor", r"\b(cursor|pointer|custom[-_]?cursor|follow[-_]?cursor)\b"),
    ("scroll", r"\b(scroll|parallax|sticky[-_]?scroll|reveal|in[-_]?view|macbook[-_]?scroll|velocity)\b"),
    ("icon", r"\b(icons?|svg|emblem|illustration|logo)\b"),
    ("layout", r"\b(layout|container|wrapper|shell|resizable|panel|divider|separator|spacer)\b"),
]

_COMPILED: list[tuple[str, re.Pattern[str]]] = [(cat, re.compile(pat, re.I)) for cat, pat in _RULES]
_CAMEL_RE = re.compile(r"([a-z0-9])([A-Z])")
_SEP_RE = re.compile(r"[_/\\\.]+")


def _normalize(text: str) -> str:
    s = _CAMEL_RE.sub(r"\1-\2", text)
    s = _SEP_RE.sub(" ", s)
    return s.lower()


def classify_component(name: str, file_path: str, base_category: str) -> str:
    """Return a fine-grained category slug for a component."""
    norm_name = _normalize(name)
    for cat, rx in _COMPILED:
        if rx.search(norm_name):
            return cat

    norm_path = _normalize(file_path)
    for cat, rx in _COMPILED:
        if rx.search(norm_path):
            return cat

    base = (base_category or "block").strip().lower()
    return base if base else "block"
