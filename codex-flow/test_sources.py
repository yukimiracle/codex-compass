"""Small in-memory Office parts and temporary source files, no project data."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify
from source_parser import build_index


class SourceInventory(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        root = patch.object(verify, "ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)

    def office(self, name, parts):
        path = self.root / name
        with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
            for member, data in parts.items():
                archive.writestr(member, data)
        return path

    def test_nonempty_lines_and_stable_file_order(self):
        first, second = self.root / "甲.md", self.root / "乙.txt"
        first.write_bytes("\ufeff标题\r\n\r\n必须提供技术方案。".encode())
        second.write_bytes(b"REPORT\n")
        files = {p.name: p for p in (first, second)}
        index = build_index(files)
        self.assertEqual(build_index(files), index)
        self.assertEqual([r["id"] for r in index["units"]], ["SRC-0001", "SRC-0002", "SRC-0003"])
        self.assertEqual(index["units"][1]["location"], "第3行")
        self.assertEqual(index["units"][0]["text"], "标题")
        self.assertEqual(index["sources"][second.name], verify.digest(b"REPORT\n"))
        self.assertFalse(index["warnings"])

    def test_word_table_and_notes(self):
        doc = self.office("要求.docx", {
            "word/document.xml": """<w:document xmlns:w="urn:w"><w:body>
                <w:p><w:r><w:t>必须</w:t></w:r><w:r><w:t>验收。</w:t></w:r></w:p>
                <w:tbl>
                  <w:tr><w:tc><w:p><w:t>设备（台）</w:t></w:p></w:tc>
                        <w:tc><w:p><w:t>留存（年）</w:t></w:p></w:tc></w:tr>
                  <w:tr><w:tc><w:p><w:t>≥1000</w:t></w:p></w:tc>
                        <w:tc><w:p><w:t>≥5</w:t></w:p></w:tc></w:tr>
                </w:tbl></w:body></w:document>""",
            "word/footnotes.xml": "<footnotes><p><t>必须本地备份</t></p></footnotes>",
            "word/header1.xml": "<hdr><p><t>规范</t></p></hdr>",
            "word/media/image1.png": b"unread",
        })
        index = build_index({doc.name: doc})
        self.assertIn("视觉信息", index["warnings"][0])
        self.assertEqual([r["text"] for r in index["units"]],
                         ["必须验收。", "设备（台） | 留存（年）", "设备（台）: ≥1000 | 留存（年）: ≥5", "必须本地备份", "规范"])
        self.assertIn("表1 第2行", index["units"][2]["location"])
        self.assertIn("脚注", index["units"][3]["location"])

    def test_powerpoint_slide_order_and_note(self):
        doc = self.office("要求.pptx", {
            "ppt/slides/slide2.xml": "<sld><p><t>3秒</t></p></sld>",
            "ppt/slides/slide10.xml": "<sld><p><t>100</t><t>台</t></p></sld>",
            "ppt/presentation.xml": """<sldIdLst xmlns:r="urn:r">
                <sldId r:id="b"/><sldId r:id="a"/></sldIdLst>""",
            "ppt/_rels/presentation.xml.rels": """<Relationships>
                <Relationship Id="a" Type="r/slide" Target="slides/slide2.xml"/>
                <Relationship Id="b" Type="r/slide" Target="/ppt/slides/slide10.xml"/></Relationships>""",
            "ppt/notesSlides/notesSlide10.xml": "<notes><p><t>例外条件</t></p></notes>",
        })
        rows = build_index({doc.name: doc})["units"]
        self.assertEqual([r["text"] for r in rows], ["100台", "3秒", "例外条件"])
        self.assertIn("幻灯片1 (slide10.xml)", rows[0]["location"])

    def test_separate_unit_column_is_attached_to_value(self):
        table = "<tbl>"
        for row in (("项目", "阈值", "单位"), ("响应时间", "≤2", "秒"), ("存储时间", "≥5", "年")):
            table += "<tr>" + "".join("<tc><p><t>%s</t></p></tc>" % v for v in row) + "</tr>"
        doc = self.office("表.docx", {"word/document.xml": table + "</tbl>"})
        rows = build_index({doc.name: doc})["units"]
        self.assertIn("阈值（秒）: ≤2", rows[1]["text"])
        self.assertIn("阈值（年）: ≥5", rows[2]["text"])

    def test_empty_bad_or_unsupported_source_rejected(self):
        path = self.root / "valid.txt"
        path.write_bytes(b"OK")
        for name, data in [("blank.txt", b" \r\n"), ("bad.txt", b"\xff"), ("bad.pptx", b"bad"),
                           ("empty.md", b""), ("image.pdf", b"pdf")]:
            p = self.root / name
            p.write_bytes(data)
            with self.subTest(name=name), self.assertRaises(ValueError):
                build_index({path.name: path, name: p})
        with self.assertRaises(ValueError):
            build_index({})
        with self.assertRaises(ValueError):
            build_index({"../other.txt": self.root / "../other.txt"})

    def test_unsafe_archive_and_xml(self):
        for extra, body in [({"../evil": "x"}, "<p><t>test</t></p>"), ({}, "<p>"),
                            ({}, "<!DOCTYPE a><p><t>x</t></p>".encode("utf-16")),
                            ({}, "<p><pic/></p>")]:
            doc = self.office("sample.docx", {"word/document.xml": body, **extra})
            with self.subTest(body=body), self.assertRaises(ValueError):
                build_index({doc.name: doc})
        body = "<p><t>" + ("x" * 800) + "</t></p>"
        doc = self.office("large.docx", {"word/document.xml": body, "word/footer1.xml": body})
        with patch.object(verify, "MAX_SIZE", 1024), self.assertRaisesRegex(ValueError, "XML 超过"):
            build_index({doc.name: doc})


if __name__ == "__main__":
    unittest.main(verbosity=2)
