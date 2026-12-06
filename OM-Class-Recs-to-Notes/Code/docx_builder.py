"""Word export driven by the document schema (direction, fonts, language, labels all come from it)."""
from __future__ import annotations
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, RGBColor
from notes_schema import fmt_time
import formulas

_PPR_AFTER_BIDI = ("w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind", "w:contextualSpacing", "w:mirrorIndents", "w:suppressOverlap",
                   "w:jc", "w:textDirection", "w:textAlignment", "w:textboxTightWrap", "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange")
_RPR_AFTER_RTL = ("w:cs", "w:em", "w:lang", "w:eastAsianLayout", "w:specVanish", "w:oMath")


def _insert_ordered(parent, tag, successors, value=None):
    el = parent.find(qn(tag))
    if el is None:
        el = OxmlElement(tag)
        nxt = next((c for c in parent if c.tag in {qn(s) for s in successors}), None)
        nxt.addprevious(el) if nxt is not None else parent.append(el)
    if value is not None:
        el.set(qn("w:val"), value)
    return el


def _bidi(ppr, on=True):
    if on:
        _insert_ordered(ppr, "w:bidi", _PPR_AFTER_BIDI)


def _rtl(rpr, on=True):
    if on:
        _insert_ordered(rpr, "w:rtl", _RPR_AFTER_RTL)


def _fonts(rpr, layout, mono=False):
    f = layout["fonts"]
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    latin = f["monospace"] if mono else f["latin"]
    rf.set(qn("w:ascii"), latin); rf.set(qn("w:hAnsi"), latin)
    rf.set(qn("w:cs"), latin if mono else f["complex"]); rf.set(qn("w:eastAsia"), f["east_asian"])


def _lang(rpr, layout):
    lg = layout["lang"]
    el = rpr.find(qn("w:lang"))
    if el is None:
        el = OxmlElement("w:lang"); rpr.append(el)
    el.set(qn("w:val"), lg["primary"]); el.set(qn("w:bidi"), lg["bidi"]); el.set(qn("w:eastAsia"), lg["east_asian"])


def _style(doc, name, layout, size, bold=False, color=None, italic=False, before=0, after=None, keep_next=False):
    st = doc.styles[name]
    rpr = st.element.get_or_add_rPr()
    _fonts(rpr, layout); _lang(rpr, layout)
    st.font.size = Pt(size); st.font.bold = bold; st.font.italic = italic
    szcs = rpr.find(qn("w:szCs"))
    if szcs is None:
        szcs = OxmlElement("w:szCs"); rpr.append(szcs)
    szcs.set(qn("w:val"), str(int(size * 2)))
    bcs = rpr.find(qn("w:bCs"))
    if bold and bcs is None:
        rpr.append(OxmlElement("w:bCs"))
    if color:
        st.font.color.rgb = RGBColor.from_string(color)
    pf = st.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(layout["paragraph"]["space_after_pt"] if after is None else after)
    pf.line_spacing = layout["paragraph"]["line_spacing"]
    pf.keep_with_next = keep_next
    if layout["paragraph"]["bidi"]:
        _bidi(st.element.get_or_add_pPr()); _rtl(rpr)
    return st


def _para(doc, text, layout, style=None, ltr=False, align=None):
    """A paragraph; any $...$ or \\(...\\) inside the text becomes a real inline Word equation."""
    p = doc.add_paragraph(style=style)
    rtl = layout["paragraph"]["bidi"] and not ltr
    if ltr:
        if layout["paragraph"]["bidi"]:
            _insert_ordered(p._p.get_or_add_pPr(), "w:bidi", _PPR_AFTER_BIDI, "0")
        p.alignment = align
    elif rtl:
        _bidi(p._p.get_or_add_pPr())  # RTL paragraphs start at the right edge by default; do not set jc
    text = str(text or "")
    parts = formulas.split_inline(text) if formulas.has_inline_math(text) else [("text", text)]
    for kind, value in parts:
        if kind == "math":
            el = formulas.omml_element(value)
            if el is not None:
                p._p.append(el); continue
            kind = "text"  # no equation support installed: keep the LaTeX visible
        if not value: continue
        run = p.add_run(value)
        rpr = run._r.get_or_add_rPr()
        if ltr:
            _fonts(rpr, layout, mono=True)
            off = OxmlElement("w:rtl"); off.set(qn("w:val"), "0")  # style-level RTL must not leak into formulas
            nxt = next((c for c in rpr if c.tag in {qn(s) for s in _RPR_AFTER_RTL}), None)
            nxt.addprevious(off) if nxt is not None else rpr.append(off)
        elif rtl:
            _rtl(rpr)
    return p


def _page_number(section, layout):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for kind, txt in (("begin", None), (None, " PAGE "), ("end", None)):
        r = p.add_run()
        if kind:
            fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), kind); r._r.append(fc)
        else:
            it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = txt; r._r.append(it)
        r.font.size = Pt(9); r.font.color.rgb = RGBColor(0x80, 0x80, 0x80)


def write_docx(schema: dict, path) -> None:
    lay = schema["language"]["layout"]
    labels = schema["language"]["labels"]
    sz = lay["font_size_pt"]
    doc = Document()

    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Cm(lay["page"]["margin_cm"]))
    if lay["page"]["mirror_section_bidi"]:
        _insert_ordered(sec._sectPr, "w:bidi", ("w:rtlGutter", "w:docGrid", "w:printerSettings", "w:sectPrChange"))
    _page_number(sec, lay)

    _style(doc, "Normal", lay, sz["body"])
    _style(doc, "Title", lay, 26, bold=True, color="1F2A44", after=4)
    _style(doc, "Heading 1", lay, sz["h1"], bold=True, color="1F2A44", before=22, after=4, keep_next=True)
    _style(doc, "Heading 2", lay, sz["h2"], bold=True, color="0B6E80", before=14, after=3, keep_next=True)
    _style(doc, "Heading 3", lay, sz["h3"], bold=True, color="374151", before=10, after=2, keep_next=True)
    for name in ("List Bullet", "List Bullet 2"):
        _style(doc, name, lay, sz["body"], after=3)
    meta_style = doc.styles.add_style("TopicMeta", 1)
    meta_style.base_style = doc.styles["Normal"]
    _style(doc, "TopicMeta", lay, sz["meta"], color="6B7280", after=8)

    doc.core_properties.title = schema["title"]
    doc.core_properties.language = lay["lang"]["primary"]

    _para(doc, schema["title"], lay, "Title")
    show_times = schema.get("options", {}).get("show_times", False)
    _para(doc, f'{schema["language"]["native_name"] or schema["language"]["language_name"]}  ·  {schema["generated_at"]}', lay, "TopicMeta")

    topics = schema["topics"]
    if len(topics) > 1:
        _para(doc, labels["topics_index"], lay, "Heading 2")
        for i, t in enumerate(topics, 1):
            _para(doc, t["title"] + (f'  ({fmt_time(t["start_seconds"])} – {fmt_time(t["end_seconds"])})' if show_times else ""), lay, "List Bullet")

    for t in topics:
        _para(doc, t["title"] or "—", lay, "Heading 1")
        if show_times:
            _para(doc, f'{labels["time_range"]}: {fmt_time(t["start_seconds"])} – {fmt_time(t["end_seconds"])}', lay, "TopicMeta")
        _blocks(doc, t["blocks"], lay)
    if schema.get("review"):
        _para(doc, labels["review"], lay, "Heading 1")
        _blocks(doc, schema["review"], lay)
    doc.save(str(path))


def _formula(doc, block, lay):
    """A displayed formula as a centred Word equation object. If the equation libraries are missing,
    the LaTeX text is written instead so nothing is lost."""
    p = doc.add_paragraph(style="Normal")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if lay["paragraph"]["bidi"]:
        _insert_ordered(p._p.get_or_add_pPr(), "w:bidi", _PPR_AFTER_BIDI, "0")
    el = formulas.omml_element(block.get("latex") or block.get("text", ""))
    if el is not None:
        p._p.append(el)
        return p
    run = p.add_run(str(block.get("text") or block.get("latex") or ""))
    rpr = run._r.get_or_add_rPr()
    _fonts(rpr, lay, mono=True)
    off = OxmlElement("w:rtl"); off.set(qn("w:val"), "0"); rpr.append(off)
    return p


def _blocks(doc, blocks, lay):
    for b in blocks:
        kind = b["type"]
        if kind == "heading":
            _para(doc, b["text"], lay, "Heading 2" if b.get("level", 1) == 1 else "Heading 3")
        elif kind == "bullet":
            _para(doc, b["text"], lay, lay["bullets"]["level2_style"] if b.get("level", 1) > 1 else lay["bullets"]["style"])
        elif kind == "formula":
            _formula(doc, b, lay)
        else:
            _para(doc, b["text"], lay, "Normal")
