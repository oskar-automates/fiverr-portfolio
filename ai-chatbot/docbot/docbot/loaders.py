"""Read PDF, Word (.docx), Markdown and HTML files into sections.

A section is a piece of text under one heading, with the file and page it came from,
so every answer can point to an exact place: "Returns policy, p. 2, Refund timing".
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

SUPPORTED = {".pdf", ".docx", ".md", ".markdown", ".txt", ".html", ".htm"}


@dataclass
class Section:
    file: str
    title: str
    heading: str
    text: str
    page: int | None = None


class DocumentError(Exception):
    """A file that cannot be read. The message is shown to the user as-is."""


def _clean(text: str) -> str:
    text = text.replace("­", "").replace(" ", " ")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # word broken over two lines
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def _title_from_name(path: Path) -> str:
    name = re.sub(r"^\d{4}-\d{2}-\d{2}[_-]", "", path.stem)
    return re.sub(r"[_-]+", " ", name).strip().capitalize()


# ---------------------------------------------------------------- PDF

def load_pdf(path: Path, rel: str) -> tuple[list[Section], int]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            raise DocumentError("the PDF is password-protected")
        pages = list(reader.pages)
    except DocumentError:
        raise
    except (PdfReadError, OSError, ValueError, KeyError) as exc:
        raise DocumentError(f"the PDF cannot be read ({exc.__class__.__name__})") from exc

    # Collect (font size, text) runs per page. Headings are set in a larger font
    # than the body text in almost every real document, so size is a reliable signal.
    page_runs: list[list[tuple[float, str]]] = []
    sizes: Counter[float] = Counter()
    for page in pages:
        runs: list[tuple[float, str]] = []

        def visit(text, cm, tm, font_dict, font_size, _runs=runs):
            if not text or not text.strip():
                if text and "\n" in text and _runs:
                    _runs.append((_runs[-1][0], "\n"))
                return
            scale = abs(tm[0]) if tm and tm[0] else 1.0
            size = round(float(font_size or 0) * scale, 1)
            _runs.append((size, text))

        try:
            page.extract_text(visitor_text=visit)
        except Exception as exc:  # pypdf raises many types on broken pages
            raise DocumentError(f"a page of the PDF cannot be read ({exc.__class__.__name__})") from exc
        for size, text in runs:
            if text.strip():
                sizes[size] += len(text)
        page_runs.append(runs)

    if not sizes:
        raise DocumentError("the PDF has no text layer (scanned image); it needs OCR first")

    body = sizes.most_common(1)[0][0]
    title = ""
    sections: list[Section] = []
    heading = ""
    buf: list[str] = []
    buf_page = 1

    def flush(page_no: int):
        nonlocal buf
        text = _clean(" ".join(buf))
        if text:
            sections.append(Section(rel, title, heading, text, page_no))
        buf = []

    page_lines: list[list[tuple[float, str]]] = []
    for runs in page_runs:
        line_size, line = None, ""
        lines: list[tuple[float, str]] = []
        for size, text in runs:
            for i, piece in enumerate(text.split("\n")):
                if i > 0:
                    lines.append((line_size or body, line.strip()))
                    line, line_size = "", None
                if piece.strip():
                    line += piece
                    line_size = max(line_size or 0, size)
        lines.append((line_size or body, line.strip()))
        page_lines.append([(sz, ln) for sz, ln in lines if ln])

    # Page headers and footers ("Company · Policy name", "Page 3") repeat on every
    # page and would end up inside the passages, so lines found on most pages go.
    def shape(line: str) -> str:
        return re.sub(r"\d+", "#", line.lower())

    repeats = Counter(shape(ln) for lines in page_lines for ln in {ln for _, ln in lines})
    min_repeat = max(2, (len(page_lines) + 1) // 2)
    drop = {k for k, n in repeats.items() if n >= min_repeat and len(k) <= 120}

    for page_no, lines in enumerate(page_lines, start=1):
        if buf:
            flush(buf_page)
        buf_page = page_no
        for size, line in lines:
            if shape(line) in drop or re.fullmatch(r"(page )?# ?(of #)?", shape(line)):
                continue
            if size >= body * 1.15 and len(line) <= 120:
                flush(page_no)
                if not title and size >= body * 1.5:
                    title = line
                    heading = ""
                else:
                    heading = line
            else:
                buf.append(line)
        flush(page_no)

    title = title or _title_from_name(path)
    for s in sections:
        s.title = title
    return sections, len(pages)


# ---------------------------------------------------------------- DOCX

def load_docx(path: Path, rel: str) -> tuple[list[Section], int]:
    import docx
    from docx.opc.exceptions import PackageNotFoundError

    try:
        document = docx.Document(str(path))
    except (PackageNotFoundError, KeyError, ValueError, OSError) as exc:
        raise DocumentError(f"the Word file cannot be read ({exc.__class__.__name__})") from exc

    title, heading = "", ""
    sections: list[Section] = []
    buf: list[str] = []
    words = 0

    def flush():
        nonlocal buf
        text = _clean("\n".join(buf))
        if text:
            sections.append(Section(rel, title, heading, text, None))
        buf = []

    def rows_as_text(table) -> list[str]:
        out = []
        rows = table.rows
        if not rows:
            return out
        header = [c.text.strip() for c in rows[0].cells]
        for row in rows[1:]:
            cells = [c.text.strip() for c in row.cells]
            line = "; ".join(f"{h}: {v}" for h, v in zip(header, cells) if v)
            if line:
                out.append(line if line.endswith((".", "!", "?")) else line + ".")
        return out

    body = document.element.body
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = docx.text.paragraph.Paragraph(child, document)
            text = para.text.strip()
            if not text:
                continue
            style = (para.style.name or "").lower() if para.style is not None else ""
            words += len(text.split())
            if style == "title":
                flush()
                title, heading = text, ""
            elif style.startswith("heading"):
                flush()
                heading = text
            else:
                buf.append(text)
        elif tag == "tbl":
            table = docx.table.Table(child, document)
            lines = rows_as_text(table)
            words += sum(len(line.split()) for line in lines)
            buf.extend(lines)
    flush()
    title = title or _title_from_name(path)
    for s in sections:
        s.title = title
    return sections, max(1, round(words / 450))


# ---------------------------------------------------------------- Markdown / text

def load_markdown(path: Path, rel: str) -> tuple[list[Section], int]:
    text = _read_text(path)
    title, heading = "", ""
    sections: list[Section] = []
    buf: list[str] = []

    def flush():
        nonlocal buf
        body = _clean("\n".join(buf))
        body = re.sub(r"\*\*|__|`", "", body)
        body = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", body)
        if body:
            sections.append(Section(rel, title, heading, body, None))
        buf = []

    for line in text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            flush()
            level, value = len(m.group(1)), m.group(2).strip()
            if level == 1 and not title:
                title, heading = value, ""
            else:
                heading = value
        elif line.strip() and not re.match(r"^\s*(-{3,}|\|?\s*:?-{3,})", line):
            buf.append(re.sub(r"^\s*[-*+]\s+", "", line).replace("|", " ").strip())
    flush()
    title = title or _title_from_name(path)
    for s in sections:
        s.title = title
    return sections, max(1, round(len(text.split()) / 450))


# ---------------------------------------------------------------- HTML

class _HTMLSections(HTMLParser):
    SKIP = {"script", "style", "nav", "footer", "header", "noscript", "svg", "form"}
    BLOCK = {"p", "li", "td", "th", "dd", "dt", "div", "br", "tr", "section", "article"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.items: list[tuple[str, str]] = []  # (kind, text)
        self._skip = 0
        self._heading: str | None = None
        self._in_title = False
        self._buf = ""

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in {"h1", "h2", "h3", "h4"}:
            self._push()
            self._heading = tag
        elif tag in self.BLOCK:
            self._push()

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag in {"h1", "h2", "h3", "h4"} and self._heading:
            text = self._buf.strip()
            self._buf = ""
            if text:
                self.items.append((self._heading, text))
            self._heading = None
        elif tag in self.BLOCK:
            self._push()

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self._buf += data

    def _push(self):
        if self._heading:
            return
        text = re.sub(r"\s+", " ", self._buf).strip()
        self._buf = ""
        if text:
            self.items.append(("text", text))


def load_html(path: Path, rel: str) -> tuple[list[Section], int]:
    parser = _HTMLSections()
    parser.feed(_read_text(path))
    parser._push()
    title = ""
    heading = ""
    sections: list[Section] = []
    buf: list[str] = []
    words = 0

    def flush():
        nonlocal buf
        text = _clean("\n".join(buf))
        if text:
            sections.append(Section(rel, title, heading, text, None))
        buf = []

    for kind, text in parser.items:
        if kind == "h1" and not title:
            flush()
            title, heading = text, ""
        elif kind.startswith("h"):
            flush()
            heading = text
        else:
            buf.append(text)
            words += len(text.split())
    flush()
    title = title or parser.title.strip() or _title_from_name(path)
    for s in sections:
        s.title = title
    return sections, max(1, round(words / 450))


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1250", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise DocumentError("the file is not text")


LOADERS = {
    ".pdf": load_pdf,
    ".docx": load_docx,
    ".md": load_markdown,
    ".markdown": load_markdown,
    ".txt": load_markdown,
    ".html": load_html,
    ".htm": load_html,
}


def load_file(path: Path, rel: str) -> tuple[list[Section], int]:
    loader = LOADERS.get(path.suffix.lower())
    if loader is None:
        raise DocumentError(f"'{path.suffix}' files are not supported (use PDF, DOCX, MD, TXT or HTML)")
    sections, pages = loader(path, rel)
    if not sections:
        raise DocumentError("no text found in the file")
    return sections, pages


def list_documents(folder: Path) -> list[Path]:
    return sorted(
        p for p in folder.rglob("*")
        if p.is_file() and p.suffix.lower() in SUPPORTED and not p.name.startswith(("~$", "."))
    )
