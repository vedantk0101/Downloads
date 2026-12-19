"""Tests for Document Intelligence service across multiple formats."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from backend.services.document_service import document_service


def _make_sample_docx(path: Path, text: str) -> None:
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)


def _make_sample_xlsx(path: Path) -> None:
    shared = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<si><t>Product</t></si><si><t>SENTINEL</t></si></sst>"
    )
    sheet1 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row></sheetData>'
        "</worksheet>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("xl/sharedStrings.xml", shared)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1)


def _make_sample_pptx(path: Path, title: str) -> None:
    slide = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        f"<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{title}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld>"
        "</p:sld>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/slides/slide1.xml", slide)


class TestDocuments(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        # Ensure temp path is allowed via project root storage or home
        self.root = Path(__file__).resolve().parent.parent / "storage" / "_test_docs"
        self.root.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)
        self.tmp.cleanup()

    def test_read_docx(self):
        p = self.root / "sample.docx"
        _make_sample_docx(p, "Hello SENTINEL DOCX")
        res = document_service.read_document(str(p))
        self.assertIn("Hello SENTINEL DOCX", res["text"])

    def test_read_xlsx(self):
        p = self.root / "sample.xlsx"
        _make_sample_xlsx(p)
        res = document_service.read_document(str(p))
        self.assertIn("Product", res["text"])
        self.assertIn("SENTINEL", res["text"])
        self.assertEqual(len(res["tables"]), 1)

    def test_read_pptx(self):
        p = self.root / "sample.pptx"
        _make_sample_pptx(p, "Quarterly Review")
        res = document_service.read_document(str(p))
        self.assertIn("Quarterly Review", res["text"])
        self.assertEqual(res["metadata"]["slides"], 1)

    def test_read_csv_and_html_and_rtf(self):
        csv_p = self.root / "data.csv"
        csv_p.write_text("name,score\nAlice,95\nBob,88\n", encoding="utf-8")
        res_csv = document_service.read_document(str(csv_p))
        self.assertEqual(res_csv["metadata"]["rows"], 3)
        self.assertIn("Alice", res_csv["text"])

        html_p = self.root / "page.html"
        html_p.write_text("<html><script>bad()</script><body><h1>Title</h1><p>Content</p></body></html>", encoding="utf-8")
        res_html = document_service.read_document(str(html_p))
        self.assertIn("Title", res_html["text"])
        self.assertNotIn("bad()", res_html["text"])

        rtf_p = self.root / "note.rtf"
        rtf_p.write_text(r"{\rtf1\ansi Hello RTF world\par Second line}", encoding="utf-8")
        res_rtf = document_service.read_document(str(rtf_p))
        self.assertIn("Hello RTF world", res_rtf["text"])

    def test_search_compare_and_convert_to_txt(self):
        a = self.root / "a.txt"
        b = self.root / "b.txt"
        a.write_text("line one\nsentinel target\nline three\n", encoding="utf-8")
        b.write_text("line one\nsentinel updated\nline three\n", encoding="utf-8")

        srch = document_service.search_in_document(str(a), "target")
        self.assertEqual(srch["match_count"], 1)

        cmp_res = document_service.compare_documents(str(a), str(b))
        self.assertGreater(cmp_res["similarity_percent"], 50.0)
        self.assertGreater(len(cmp_res["diff_lines"]), 0)

        docx_p = self.root / "conv.docx"
        _make_sample_docx(docx_p, "Converted text content")
        conv = document_service.convert_document(str(docx_p), "txt")
        out_p = Path(conv["output_path"])
        try:
            self.assertTrue(out_p.exists())
            self.assertIn("Converted text content", out_p.read_text(encoding="utf-8"))
        finally:
            out_p.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
