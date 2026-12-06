"""Formulas: LaTeX in, MathML for the app preview and OMML for real, editable Word equations.

The notes model writes formulas as LaTeX (block field `latex`, or `$...$` inline). This module turns
that into
  * MathML, rendered natively by the app's browser, and
  * OMML (Office Math Markup), inserted into the .docx so Word shows a genuine equation object the
    student can click, edit or retype - not a picture and not a code line.
Both libraries are optional at run time: without them the app falls back to plain text, so an
existing installation never breaks.
"""
from __future__ import annotations

import re
from functools import lru_cache

M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"

try:
    import latex2mathml.converter as _l2m
except Exception:  # pragma: no cover - optional dependency
    _l2m = None
try:
    import mathml2omml as _m2o
except Exception:  # pragma: no cover - optional dependency
    _m2o = None

available = _l2m is not None and _m2o is not None
_INLINE = re.compile(r"(?<!\\)\$(?!\$)(.+?)(?<!\\)\$|\\\((.+?)\\\)", re.S)


def clean(latex) -> str:
    """LaTeX with any $, $$, \\[ \\] or \\( \\) fences removed."""
    s = str(latex or "").strip()
    s = re.sub(r"^\s*\${1,2}", "", s)
    s = re.sub(r"\${1,2}\s*$", "", s)
    s = re.sub(r"^\\[\[(]|\\[\])]\s*$", "", s.strip())
    return s.strip()


@lru_cache(maxsize=512)
def mathml(latex) -> str:
    """MathML markup for embedding in the page; '' when LaTeX is empty or cannot be parsed."""
    tex = clean(latex)
    if not tex or _l2m is None:
        return ""
    try:
        return _l2m.convert(tex)
    except Exception:
        return ""


def omml_element(latex):
    """lxml <m:oMath> element for a Word paragraph, or None."""
    xml = _omml(latex)
    if not xml:
        return None
    from docx.oxml import parse_xml
    try:
        return parse_xml(xml)
    except Exception:
        return None


@lru_cache(maxsize=512)
def _omml(latex) -> str:
    tex = clean(latex)
    if not tex or _l2m is None or _m2o is None:
        return ""
    try:
        inner = _m2o.convert(_l2m.convert(tex))
    except Exception:
        return ""
    if not inner:
        return ""
    wrapped = inner if inner.lstrip().startswith("<m:oMath") else f"<m:oMath>{inner}</m:oMath>"
    return _unwrap_boxes(wrapped)


def _unwrap_boxes(xml: str) -> str:
    """mathml2omml wraps every group in <m:box>; Word needs the bare expression, so drop the wrappers."""
    from lxml import etree
    body = xml.strip()
    body = re.sub(r"^<m:oMath[^>]*>|</m:oMath>$", "", body)
    doc = etree.fromstring(f'<m:oMath xmlns:m="{M_NS}">{body}</m:oMath>')
    for box in list(doc.iter(f"{{{M_NS}}}box")):
        inner = box.find(f"{{{M_NS}}}e")
        parent = box.getparent()
        where = list(parent).index(box)
        parent.remove(box)
        if inner is None:
            continue
        for offset, child in enumerate(list(inner)):
            parent.insert(where + offset, child)
    return etree.tostring(doc, encoding="unicode")


def split_inline(text):
    """[(kind, value)] where kind is 'text' or 'math'; math is the LaTeX inside $...$ or \\(...\\)."""
    out, pos = [], 0
    for m in _INLINE.finditer(text or ""):
        if m.start() > pos:
            out.append(("text", text[pos:m.start()]))
        out.append(("math", m.group(1) if m.group(1) is not None else m.group(2)))
        pos = m.end()
    if pos < len(text or ""):
        out.append(("text", text[pos:]))
    return out


def has_inline_math(text) -> bool:
    return bool(_INLINE.search(text or ""))


def latex_of(text) -> str:
    """The first inline formula in a text, used when a model puts LaTeX in `text` instead of `latex`."""
    m = _INLINE.search(text or "")
    if m:
        return (m.group(1) or m.group(2) or "").strip()
    return clean(text) if "\\" in (text or "") else ""
