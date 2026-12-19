"""Real Document Intelligence Service.

Supports reading, searching, extracting tables, comparing, and converting documents.
Uses installed libraries (pypdf, python-docx, openpyxl, python-pptx, Pillow, reportlab)
and clean pure-Python XML/zipfile fallbacks for Office/OpenDocument formats.
Preserves originals during conversion and reports missing optional tools clearly.
"""

from __future__ import annotations

import csv
import difflib
import html.parser
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import settings
from backend.security.validator import validate_file_path

TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".jsx", ".ts", ".tsx", ".json", ".yaml", ".yml",
    ".toml", ".ini", ".cfg", ".env", ".log", ".sql", ".css", ".xml", ".java",
    ".c", ".cpp", ".h", ".hpp", ".cs", ".go", ".rs", ".sh", ".ps1", ".bat",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tiff", ".gif"}
MAX_READ_BYTES = 25 * 1024 * 1024  # 25 MB safety limit
MAX_RETURN_CHARS = 60000


class _HTMLTextExtractor(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self.parts: List[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag.lower() in {"script", "style", "noscript"}:
            self._skip = True
        elif tag.lower() in {"p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript"}:
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip and data.strip():
            self.parts.append(data)


def _strip_rtf(raw: str) -> str:
    text = re.sub(r"\\par[d]?", "\n", raw)
    text = re.sub(r"\\'[0-9a-fA-F]{2}", " ", text)
    text = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", text)
    text = text.replace("{", "").replace("}", "")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _read_docx_xml(path: Path) -> Dict[str, Any]:
    paragraphs: List[str] = []
    tables: List[List[List[str]]] = []
    with zipfile.ZipFile(path, "r") as zf:
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    for p in root.findall(".//w:body/w:p", ns):
        txt = "".join(t.text or "" for t in p.findall(".//w:t", ns)).strip()
        if txt:
            paragraphs.append(txt)
    for tbl in root.findall(".//w:tbl", ns):
        rows_data: List[List[str]] = []
        for tr in tbl.findall(".//w:tr", ns):
            cells = ["".join(t.text or "" for t in tc.findall(".//w:t", ns)).strip() for tc in tr.findall(".//w:tc", ns)]
            if any(cells):
                rows_data.append(cells)
        if rows_data:
            tables.append(rows_data)
    return {"text": "\n".join(paragraphs), "tables": tables}


def _read_xlsx_xml(path: Path) -> Dict[str, Any]:
    tables: List[Dict[str, Any]] = []
    lines: List[str] = []
    with zipfile.ZipFile(path, "r") as zf:
        shared: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sroot:
                texts = [elem.text or "" for elem in si.iter() if elem.tag.endswith("}t")]
                shared.append("".join(texts))
        sheet_names = sorted(n for n in zf.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        for idx, name in enumerate(sheet_names, start=1):
            root = ET.fromstring(zf.read(name))
            rows: List[List[str]] = []
            for row in root.iter():
                if not row.tag.endswith("}row"):
                    continue
                row_vals: List[str] = []
                for c in row:
                    if not c.tag.endswith("}c"):
                        continue
                    ctype = c.attrib.get("t", "")
                    val_text = ""
                    for child in c:
                        if child.tag.endswith("}v") and child.text is not None:
                            if ctype == "s":
                                try:
                                    val_text = shared[int(child.text)]
                                except (ValueError, IndexError):
                                    val_text = child.text
                            else:
                                val_text = child.text
                        elif child.tag.endswith("}is"):
                            val_text = "".join(e.text or "" for e in child.iter() if e.tag.endswith("}t"))
                    row_vals.append(val_text)
                if any(v != "" for v in row_vals):
                    rows.append(row_vals)
            sheet_label = f"Sheet {idx}"
            tables.append({"sheet": sheet_label, "rows": rows[:200], "total_rows": len(rows)})
            lines.append(f"=== {sheet_label} ({len(rows)} rows) ===")
            for r in rows[:100]:
                lines.append(" | ".join(r))
    return {"text": "\n".join(lines), "tables": tables}


def _read_pptx_xml(path: Path) -> Dict[str, Any]:
    slides: List[Dict[str, Any]] = []
    lines: List[str] = []
    with zipfile.ZipFile(path, "r") as zf:
        slide_names = sorted(
            (n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
            key=lambda s: int(re.findall(r"\d+", s)[-1]),
        )
        for idx, sname in enumerate(slide_names, start=1):
            root = ET.fromstring(zf.read(sname))
            texts = [el.text.strip() for el in root.iter() if el.tag.endswith("}t") and el.text and el.text.strip()]
            slide_text = "\n".join(texts)
            slides.append({"slide": idx, "text": slide_text})
            lines.append(f"--- Slide {idx} ---\n{slide_text}")
    return {"text": "\n\n".join(lines), "slides": slides}


def _read_odt_xml(path: Path) -> str:
    with zipfile.ZipFile(path, "r") as zf:
        root = ET.fromstring(zf.read("content.xml"))
    parts: List[str] = []
    for el in root.iter():
        if el.tag.endswith("}p") or el.tag.endswith("}h"):
            txt = "".join(el.itertext()).strip()
            if txt:
                parts.append(txt)
    return "\n".join(parts)


class DocumentService:
    def read_document(self, raw_path: str, max_chars: int = MAX_RETURN_CHARS) -> Dict[str, Any]:
        path = validate_file_path(raw_path, allow_nonexistent=False, write_operation=False)
        if path.is_dir():
            raise ValueError(f"Expected a file, got a directory: {path}")
        size = path.stat().st_size
        if size > MAX_READ_BYTES:
            raise ValueError(f"File exceeds maximum supported read size ({MAX_READ_BYTES // (1024 * 1024)} MB).")

        ext = path.suffix.lower()
        text = ""
        metadata: Dict[str, Any] = {
            "name": path.name,
            "path": str(path),
            "extension": ext,
            "size_bytes": size,
        }
        tables: Any = []
        notes: List[str] = []

        if ext == ".pdf":
            try:
                from pypdf import PdfReader  # type: ignore

                reader = PdfReader(str(path))
                metadata["pages"] = len(reader.pages)
                pages_text = []
                for i, page in enumerate(reader.pages, start=1):
                    extracted = page.extract_text() or ""
                    if extracted.strip():
                        pages_text.append(f"--- Page {i} ---\n{extracted}")
                text = "\n\n".join(pages_text)
                if not text.strip():
                    notes.append("No selectable text found. This PDF may be scanned and require OCR.")
            except ImportError as exc:
                raise RuntimeError("Reading PDFs requires `pypdf`. Install it with `pip install pypdf`.") from exc

        elif ext == ".docx":
            result = _read_docx_xml(path)
            text = result["text"]
            tables = result["tables"]

        elif ext == ".doc":
            libreoffice = shutil.which("soffice") or shutil.which("libreoffice")
            if libreoffice:
                converted = self.convert_document(str(path), "pdf")
                return self.read_document(converted["output_path"], max_chars=max_chars)
            raise RuntimeError(
                "Legacy binary .doc format requires LibreOffice or Microsoft Word to extract accurately. Convert to .docx or install LibreOffice."
            )

        elif ext == ".xlsx":
            result = _read_xlsx_xml(path)
            text = result["text"]
            tables = result["tables"]

        elif ext == ".pptx":
            result = _read_pptx_xml(path)
            text = result["text"]
            metadata["slides"] = len(result["slides"])

        elif ext == ".odt":
            text = _read_odt_xml(path)

        elif ext == ".csv":
            raw = path.read_text(encoding="utf-8", errors="replace")
            reader = list(csv.reader(raw.splitlines()))
            tables = [{"sheet": path.name, "rows": reader[:200], "total_rows": len(reader)}]
            text = "\n".join(" | ".join(r) for r in reader[:200])
            metadata["rows"] = len(reader)

        elif ext in {".html", ".htm"}:
            parser = _HTMLTextExtractor()
            parser.feed(path.read_text(encoding="utf-8", errors="replace"))
            text = re.sub(r"\n{3,}", "\n\n", " ".join(parser.parts)).strip()

        elif ext == ".rtf":
            text = _strip_rtf(path.read_text(encoding="utf-8", errors="replace"))

        elif ext in IMAGE_EXTENSIONS:
            metadata["type"] = "image"
            try:
                from PIL import Image  # type: ignore

                with Image.open(path) as img:
                    metadata["dimensions"] = f"{img.width}x{img.height}"
                    metadata["mode"] = img.mode
            except ImportError:
                pass
            text = f"Image file: {path.name} ({size} bytes)."
            notes.append("OCR text extraction requires pytesseract + Tesseract OCR installed on Windows.")

        elif ext in TEXT_EXTENSIONS or ext == "":
            text = path.read_text(encoding="utf-8", errors="replace")

        else:
            raise ValueError(f"Unsupported document format: {ext or '(no extension)'}")

        truncated = len(text) > max_chars
        return {
            "metadata": metadata,
            "text": text[:max_chars],
            "truncated": truncated,
            "char_count": len(text),
            "tables": tables,
            "notes": notes,
        }

    def search_in_document(self, raw_path: str, query: str) -> Dict[str, Any]:
        doc = self.read_document(raw_path, max_chars=250000)
        q_lower = query.lower().strip()
        matches: List[Dict[str, Any]] = []
        for idx, line in enumerate(doc["text"].splitlines(), start=1):
            if q_lower in line.lower():
                matches.append({"line": idx, "excerpt": line.strip()[:300]})
                if len(matches) >= 50:
                    break
        return {
            "path": doc["metadata"]["path"],
            "query": query,
            "match_count": len(matches),
            "matches": matches,
        }

    def compare_documents(self, path_a: str, path_b: str) -> Dict[str, Any]:
        doc_a = self.read_document(path_a, max_chars=120000)
        doc_b = self.read_document(path_b, max_chars=120000)
        lines_a = doc_a["text"].splitlines()
        lines_b = doc_b["text"].splitlines()
        ratio = round(difflib.SequenceMatcher(None, doc_a["text"], doc_b["text"]).ratio() * 100, 1)
        diff = list(
            difflib.unified_diff(
                lines_a[:500],
                lines_b[:500],
                fromfile=doc_a["metadata"]["name"],
                tofile=doc_b["metadata"]["name"],
                lineterm="",
            )
        )
        return {
            "document_a": doc_a["metadata"]["name"],
            "document_b": doc_b["metadata"]["name"],
            "similarity_percent": ratio,
            "diff_lines": diff[:250],
            "total_diff_lines": len(diff),
        }

    def convert_document(self, raw_path: str, target_format: str) -> Dict[str, Any]:
        src = validate_file_path(raw_path, allow_nonexistent=False, write_operation=False)
        fmt = target_format.lower().lstrip(".")
        out_dir = settings.storage_dir / "conversions"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{src.stem}.{fmt}"
        counter = 1
        while out_path.exists():
            out_path = out_dir / f"{src.stem}_{counter}.{fmt}"
            counter += 1

        src_ext = src.suffix.lower()

        # PDF -> TXT
        if src_ext == ".pdf" and fmt == "txt":
            doc = self.read_document(str(src), max_chars=1000000)
            out_path.write_text(doc["text"], encoding="utf-8")
            return {"original_path": str(src), "output_path": str(out_path), "format": fmt, "engine": "pypdf"}

        # Any readable doc -> TXT
        if fmt == "txt":
            doc = self.read_document(str(src), max_chars=1000000)
            out_path.write_text(doc["text"], encoding="utf-8")
            return {"original_path": str(src), "output_path": str(out_path), "format": fmt, "engine": "sentinel_reader"}

        # Image -> PDF
        if src_ext in IMAGE_EXTENSIONS and fmt == "pdf":
            try:
                from PIL import Image  # type: ignore

                with Image.open(src) as img:
                    rgb = img.convert("RGB")
                    rgb.save(out_path, "PDF")
                return {"original_path": str(src), "output_path": str(out_path), "format": fmt, "engine": "Pillow"}
            except ImportError as exc:
                raise RuntimeError(
                    "Creating PDFs from images requires Pillow (`pip install Pillow`). Original file preserved."
                ) from exc

        # Office/ODT/TXT/HTML -> PDF via LibreOffice headless when installed
        if fmt == "pdf":
            libreoffice = shutil.which("soffice") or shutil.which("libreoffice")
            if libreoffice:
                proc = subprocess.run(
                    [libreoffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(src)],
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                )
                expected = out_dir / f"{src.stem}.pdf"
                if proc.returncode == 0 and expected.exists():
                    return {
                        "original_path": str(src),
                        "output_path": str(expected),
                        "format": "pdf",
                        "engine": "LibreOffice",
                    }
                raise RuntimeError(f"LibreOffice conversion failed: {proc.stderr or proc.stdout}")
            # Fallback: reportlab plain-text PDF if installed
            try:
                from reportlab.lib.pagesizes import letter  # type: ignore
                from reportlab.pdfgen import canvas  # type: ignore

                doc = self.read_document(str(src), max_chars=100000)
                c = canvas.Canvas(str(out_path), pagesize=letter)
                width, height = letter
                y = height - 48
                c.setFont("Helvetica", 10)
                for line in doc["text"].splitlines():
                    if y < 48:
                        c.showPage()
                        c.setFont("Helvetica", 10)
                        y = height - 48
                    c.drawString(40, y, line[:110])
                    y -= 14
                c.save()
                return {
                    "original_path": str(src),
                    "output_path": str(out_path),
                    "format": "pdf",
                    "engine": "reportlab (text layout)",
                }
            except ImportError as exc:
                raise RuntimeError(
                    "Converting documents to PDF requires LibreOffice (`soffice`) or `reportlab`. Original file was preserved."
                ) from exc

        raise RuntimeError(
            f"Conversion from {src_ext} to .{fmt} is not currently supported without external software (e.g. LibreOffice)."
        )


document_service = DocumentService()
