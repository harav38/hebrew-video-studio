# -*- coding: utf-8 -*-
"""
request_docx.py - קובץ הוורד המעוצב של "שליחה לתמלול" .

העיצוב נלקח מהמערכת הקודמת שרצה בשרת (הצוות רגיל אליו): Arial, כותרת כחולה כהה, שורת פרטים אפורה על רקע בהיר,
כותרות פרק כחולות עם קו דק, חותמת זמן כתומה בתחילת פסקה, ציטוטים על רקע חם, שורת תחתית.
כללי ה-RTL נלקחים מ-hebrew_docx_template.py (bidi מוכנס במקום הנכון, בלי jc=right, שפה he-IL).

קלט: קובץ Markdown פשוט שנכתב על ידי transcribe_request.py:
  # כותרת            שורה ראשונה
  פרטים: א | ב | ג   שורת הפרטים
  הערה: ...          הערות (נטוי, רקע צהבהב)
  ## כותרת פרק
  [0:12] **דובר 1:** טקסט    פסקה; חותמת הזמן וסימון הדובר אופציונליים
  - נקודה
  > "ציטוט" [0:12]
  תחתית: ...         שורת התחתית

שימוש: python -I request_docx.py <קובץ.md>   → אותו שם עם סיומת docx
"""
import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
from docx import Document  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Pt, RGBColor, Cm  # noqa: E402
from hebrew_docx_template import set_rtl_paragraph, style_run, set_run_lang_hebrew, successors_of, add_page_numbers  # noqa: E402

FONT = "Arial"
C_PRIMARY, C_ACCENT = RGBColor(0x1F, 0x4E, 0x79), RGBColor(0x2E, 0x74, 0xB5)
C_MUTED, C_TS, C_INK = RGBColor(0x6B, 0x6B, 0x6B), RGBColor(0xB0, 0x50, 0x21), RGBColor(0x1A, 0x1A, 0x1A)
TS_RE = re.compile(r"^\[(\d{1,2}:\d{2}(?::\d{2})?)\]\s*")
TS_END_RE = re.compile(r"\s*\[(\d{1,2}:\d{2}(?::\d{2})?)\]\s*$")


def run(p, text, size=12, bold=False, italic=False, color=C_INK):
    r = p.add_run(text)
    style_run(r, size=size, bold=bold, italic=italic, font=FONT)
    r.font.color.rgb = color
    set_run_lang_hebrew(r._r.get_or_add_rPr())
    return r


def par(doc, before=0, after=6, center=False, spacing=None):
    p = doc.add_paragraph()
    set_rtl_paragraph(p)
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    if spacing:
        p.paragraph_format.line_spacing = spacing
    return p


def border(p, color="1F4E79", size="12"):
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    b = OxmlElement("w:bottom")
    for k, v in (("val", "single"), ("sz", size), ("space", "4"), ("color", color)):
        b.set(qn("w:" + k), v)
    pBdr.append(b)
    pPr.insert_element_before(pBdr, *successors_of("w:pBdr"))


def shade(p, fill):
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    for k, v in (("val", "clear"), ("color", "auto"), ("fill", fill)):
        shd.set(qn("w:" + k), v)
    pPr.insert_element_before(shd, *successors_of("w:shd"))


def rich(p, text, size=12, italic=False):
    """טקסט עם **מודגש**; סימון דובר (**דובר N:**) מקבל את הכחול."""
    for part in re.split(r"(\*\*.+?\*\*)", text):
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            inner = part[2:-2]
            run(p, inner, size=size, bold=True, italic=italic, color=C_ACCENT if inner.startswith("דובר ") else C_INK)
        elif part:
            run(p, part, size=size, italic=italic)


def build(md_path):
    text = open(md_path, encoding="utf-8").read().replace("—", "-").replace("–", "-")
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21)
    sec.top_margin = sec.bottom_margin = Cm(2)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec._sectPr.append(OxmlElement("w:bidi"))
    try:
        add_page_numbers(sec)
    except Exception:  # noqa: BLE001
        pass
    footer = ""
    for raw in text.split("\n"):
        s = raw.strip()
        if not s or s == "---":
            continue
        if s.startswith("# "):
            run(par(doc, after=2), s[2:].strip(), size=22, bold=True, color=C_PRIMARY)
        elif s.startswith("פרטים: "):
            p = par(doc, after=10)
            for i, item in enumerate(x.strip() for x in s[len("פרטים: "):].split(" | ") if x.strip()):
                if i:
                    run(p, "  |  ", size=10, color=C_MUTED)
                label, sep, val = item.partition(": ")
                if sep and not label.startswith("http"):
                    run(p, label + ": ", size=10, bold=True, color=C_MUTED); run(p, val, size=10, color=C_MUTED)
                else:
                    run(p, item, size=10, color=C_MUTED)
            shade(p, "F2F6FB"); border(p)
        elif s.startswith("הערה: "):
            p = par(doc, after=8)
            run(p, s, size=10.5, italic=True, color=C_MUTED)
            shade(p, "FFF8E1")
        elif s.startswith("תחתית: "):
            footer = s[len("תחתית: "):]
        elif s.startswith("## "):
            p = par(doc, before=14, after=6)
            run(p, s[3:].strip(), size=15, bold=True, color=C_ACCENT)
            border(p, color="B8CCE4", size="6")
        elif s.startswith("> "):
            q = s[2:].strip()
            m = TS_END_RE.search(q)
            ts = m.group(1) if m else ""
            q = TS_END_RE.sub("", q) if m else q
            p = par(doc, after=6, spacing=1.25)
            p.paragraph_format.left_indent = Cm(0.8)   # בפסקה מימין לשמאל left = צד ההתחלה (ימין)
            shade(p, "FBF4EC")
            run(p, q, size=12, italic=True)
            if ts:
                run(p, "  [" + ts + "]", size=9, color=C_MUTED)
        elif s.startswith("- ") or s.startswith("* "):
            p = par(doc, after=4, spacing=1.2)
            p.paragraph_format.left_indent = Cm(0.6)
            p.paragraph_format.first_line_indent = Cm(-0.5)
            run(p, "• ", size=12, bold=True, color=C_ACCENT)
            rich(p, s[2:].strip(), size=12)
        else:
            p = par(doc, after=8, spacing=1.3)
            m = TS_RE.match(s)
            if m:
                run(p, "[" + m.group(1) + "]  ", size=9, bold=True, color=C_TS)
                s = s[m.end():]
            rich(p, s, size=12)
    if footer:
        run(par(doc, before=18, after=0, center=True), footer, size=8, italic=True, color=C_MUTED)
    out = os.path.splitext(md_path)[0] + ".docx"
    doc.save(out)
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2 or not os.path.isfile(sys.argv[1]):
        print("שימוש: python request_docx.py <קובץ.md>"); sys.exit(1)
    o = build(sys.argv[1])
    print(f"saved: {o} ({os.path.getsize(o)} bytes)")
