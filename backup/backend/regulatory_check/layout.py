"""Page layout and quote location.

``pages.json`` keeps each page's text lines and word boxes, so the view can
show a real line range and a PDF overlay can highlight evidence. The locator
never invents a line: when a quote cannot be found it returns ``None`` and
the caller records ``lineStart: null``.

Extraction uses PyMuPDF (open source) because it exposes line/word coordinates
needed for highlighting.
"""

from __future__ import annotations

import re
import unicodedata
from io import BytesIO
from pathlib import Path
from typing import Any, BinaryIO

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class Box(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int
    x0: float
    top: float
    x1: float
    bottom: float


class Word(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    x0: float
    top: float
    x1: float
    bottom: float


class Line(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: int
    text: str
    x0: float | None = None
    top: float | None = None
    x1: float | None = None
    bottom: float | None = None

    def box(self, page: int) -> Box | None:
        if None in (self.x0, self.top, self.x1, self.bottom):
            return None

        return Box(
            page=page,
            x0=float(self.x0),  # type: ignore[arg-type]
            top=float(self.top),  # type: ignore[arg-type]
            x1=float(self.x1),  # type: ignore[arg-type]
            bottom=float(self.bottom),  # type: ignore[arg-type]
        )


class PageLayout(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int
    width: float = 0.0
    height: float = 0.0
    lines: list[Line] = Field(default_factory=list)
    words: list[Word] = Field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines if line.text.strip())


class Evidence(BaseModel):
    """Where a quote was found, in page and line terms.

    The evidence object is embedded in ``regulatory.jsonld``, whose schema is
    camelCase, so this model aliases its fields as well.
    """

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )

    page_number: int
    page_end: int | None = None
    line_start: int | None = None
    line_end: int | None = None
    text: str
    bounding_boxes: list[Box] = Field(default_factory=list)


# ---------------------------------------------------------------- extraction


def _pymupdf():
    import pymupdf

    return pymupdf


def _open_pdf(source: str | Path | BinaryIO | bytes | bytearray):
    pymupdf = _pymupdf()

    if isinstance(source, (bytes, bytearray)):
        return pymupdf.open(stream=bytes(source), filetype="pdf")

    if hasattr(source, "read"):
        data = source.read()
        if hasattr(source, "seek"):
            try:
                source.seek(0)
            except Exception:  # noqa: BLE001
                pass
        return pymupdf.open(stream=data, filetype="pdf")

    return pymupdf.open(str(source))


def _line_words(page: Any) -> list[Word]:
    words: list[Word] = []

    for item in page.get_text("words") or []:
        try:
            x0, top, x1, bottom, text = item[:5]
            text = str(text).strip()
        except Exception:  # noqa: BLE001
            continue

        if not text:
            continue

        words.append(
            Word(
                text=text,
                x0=float(x0),
                top=float(top),
                x1=float(x1),
                bottom=float(bottom),
            )
        )

    return words


def _lines_from_dict(page: Any) -> list[Line]:
    lines: list[Line] = []
    number = 0

    for block in page.get_text("dict").get("blocks", []):
        if block.get("type") != 0:
            continue

        for raw_line in block.get("lines", []):
            parts: list[str] = []
            for span in raw_line.get("spans", []):
                text = str(span.get("text") or "")
                if text:
                    parts.append(text)

            text = " ".join("".join(parts).split()).strip()
            if not text:
                continue

            bbox = raw_line.get("bbox") or [None, None, None, None]
            number += 1
            lines.append(
                Line(
                    number=number,
                    text=text,
                    x0=float(bbox[0]) if bbox[0] is not None else None,
                    top=float(bbox[1]) if bbox[1] is not None else None,
                    x1=float(bbox[2]) if bbox[2] is not None else None,
                    bottom=float(bbox[3]) if bbox[3] is not None else None,
                )
            )

    return lines


def layout_from_pdf(source: str | Path | BinaryIO | bytes | bytearray) -> list[PageLayout]:
    """Text lines and word boxes for every page, via PyMuPDF."""

    pages: list[PageLayout] = []

    with _open_pdf(source) as doc:
        for index, page in enumerate(doc, start=1):
            words = _line_words(page)
            lines = _lines_from_dict(page)

            if not lines:
                text = page.get_text("text") or ""
                lines = [
                    Line(number=number, text=line.strip())
                    for number, line in enumerate(text.splitlines(), start=1)
                    if line.strip()
                ]

            rect = page.rect
            pages.append(
                PageLayout(
                    page=index,
                    width=float(rect.width),
                    height=float(rect.height),
                    lines=lines,
                    words=words,
                )
            )

    return pages


def render_page_png(
    source: str | Path | BinaryIO | bytes | bytearray,
    page: int,
    *,
    dpi: int = 144,
) -> bytes:
    """Render one PDF page as PNG for a highlight overlay."""

    if page < 1:
        raise ValueError("page must be >= 1")

    scale = max(72, min(dpi, 300)) / 72

    with _open_pdf(source) as doc:
        if page > len(doc):
            raise IndexError(page)

        pix = doc[page - 1].get_pixmap(matrix=_pymupdf().Matrix(scale, scale), alpha=False)
        return pix.tobytes("png")


def write_pages(pages: list[PageLayout], path: str | Path) -> Path:
    from .meta import write_json

    return write_json(
        path,
        [page.model_dump(mode="json") for page in pages],
    )


def read_pages(path: str | Path) -> list[PageLayout]:
    from .meta import read_json

    data = read_json(path, default=None)

    if not isinstance(data, list):
        return []

    pages: list[PageLayout] = []

    for item in data:
        try:
            pages.append(PageLayout.model_validate(item))
        except Exception:  # noqa: BLE001 - skip one bad page, keep the rest
            continue

    return pages


# ---------------------------------------------------------------- location


_LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}
_SPACE = re.compile(r"\s+")


def normalise_text(text: str) -> str:
    """A comparison form: NFKC, no ligatures, single spaces, lower case."""

    value = unicodedata.normalize("NFKC", text or "")

    for source, replacement in _LIGATURES.items():
        value = value.replace(source, replacement)

    value = value.replace("\u00ad", "").replace("\u2019", "'")
    return _SPACE.sub(" ", value).strip().casefold()


def _find_in(entries: list[PageLayout], needle: str) -> Evidence | None:
    """Find ``needle`` in the joined lines of ``entries``."""

    haystack = ""
    spans: list[tuple[int, int, int, Line]] = []

    for page in entries:
        for line in page.lines:
            text = normalise_text(line.text)

            if not text:
                continue

            start = len(haystack) + 1 if haystack else 0
            haystack = f"{haystack} {text}" if haystack else text
            spans.append((start, start + len(text), page.page, line))

    if not haystack or not needle:
        return None

    index = haystack.find(needle)

    if index < 0:
        # Tolerate punctuation and spacing differences, but not different words.
        words = [re.escape(word) for word in needle.split() if word]

        if len(words) < 4:
            return None

        pattern = re.compile(r"\s*".join(words))

        match = pattern.search(haystack)

        if match is None:
            return None

        index, end = match.start(), match.end()
    else:
        end = index + len(needle)

    hits = [
        (page_number, line)
        for start, stop, page_number, line in spans
        if start < end and stop > index
    ]

    if not hits:
        return None

    first_page, first_line = hits[0]
    last_page, last_line = hits[-1]
    boxes: list[Box] = []
    seen: set[tuple[int, int]] = set()

    for page_number, line in hits:
        box = line.box(page_number)

        if box is None:
            continue

        key = (page_number, line.number)

        if key in seen:
            continue

        seen.add(key)
        boxes.append(box)

    return Evidence(
        page_number=first_page,
        page_end=last_page if last_page != first_page else None,
        line_start=first_line.number,
        line_end=last_line.number,
        text=needle,
        bounding_boxes=boxes,
    )


def locate_quote(
    pages: list[PageLayout],
    page: int,
    quote: str,
) -> Evidence | None:
    """Locate ``quote``, trying the stated page, then its neighbours.

    A quote that spans a page break is matched against the stated page and
    the following page. When nothing matches, ``None`` is returned; there is
    no nearest-line guess.
    """

    if not pages or not quote.strip():
        return None

    needle = normalise_text(quote)

    if not needle:
        return None

    by_number = {item.page: item for item in pages}
    order: list[int] = []

    if page in by_number:
        order.append(page)

    for distance in (1, 2, 3):
        for candidate in (page - distance, page + distance):
            if candidate in by_number and candidate not in order:
                order.append(candidate)

    for number in order:
        found = _find_in([by_number[number]], needle)

        if found is not None:
            return found

    # Cross-page quotes: the stated page and the next one.
    for number in order:
        following = by_number.get(number + 1)

        if following is None:
            continue

        found = _find_in([by_number[number], following], needle)

        if found is not None:
            return found

    return None


__all__ = [
    "Box",
    "Evidence",
    "Line",
    "PageLayout",
    "Word",
    "layout_from_pdf",
    "locate_quote",
    "normalise_text",
    "read_pages",
    "write_pages",
]
