"""Stable local source inventory. Never open a link or unpack an Office file on disk."""
from io import BytesIO, StringIO
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile
from zlib import error as CompressionError

import verify
from verify import blob, checked, digest, require


TEXT = {".txt", ".md", ".markdown", ".rst", ".csv", ".tsv"}
HEADER = re.compile(r"^(?:序号|编号|名称|类别|项目|指标|参数|要求|单位|计量单位|量纲|备注|项目名称|设备名称|"
                    r"指标名称|技术要求|验收标准|指标值|参数值|性能要求|功能要求)$|[（(][^()（）]{1,15}[）)]$")
VALUE_LABELS = {"指标", "参数", "要求", "指标值", "参数值", "数量", "阈值", "技术要求", "性能要求",
                "数值", "目标值", "限值", "最小值", "最大值", "验收标准"}
OBJECTS = {"blip", "pic", "pict", "imagedata", "oleObject", "OLEObject", "altChunk",
           "chart", "relIds", "oMath", "graphicDataExternal"}


def _tag(node):
    return node.tag.rsplit("}", 1)[-1]


def _children(root, tags):
    """Descend through wrappers, stopping at the first block to avoid double counting."""
    stack = [root]
    while stack:
        node = stack.pop()
        if _tag(node) in tags:
            yield node
        else:
            stack.extend(reversed(node))


def _text(node):
    parts = []
    for child in node.iter():
        tag = _tag(child)
        if tag == "t":
            parts.append(child.text or "")
        elif tag == "tab":
            parts.append("\t")
        elif tag in {"br", "cr", "p"}:
            parts.append("\n")
    return "".join(parts).strip()


def _rows(table, location, warnings):
    labels = []
    if any((n is not table and _tag(n) in {"tbl", "gridSpan", "hMerge", "vMerge"})
           or {"gridSpan", "rowSpan", "vMerge", "hMerge"}.intersection(n.attrib)
           for n in table.iter()):
        warnings.add(location + " 含合并单元格或嵌套表，需核对行列对应关系")
    for i, row in enumerate(_children(table, {"tr"}), 1):
        values = [_text(c) for c in _children(row, {"tc"})]
        if not any(values):
            continue
        # A first row of data is not necessarily a header. Repeat only identifiable labels.
        if i == 1 and (any(_tag(n) == "tblHeader" for n in row.iter())
                       or any(HEADER.search(s) for s in values)):
            labels = values
        if i > 1 and labels and len(labels) == len(values):
            # A separate unit column often carries the only link between a number and its unit.
            units = [v for h, v in zip(labels, values) if h in {"单位", "计量单位", "量纲"} and v]
            fields = []
            for label, value in zip(labels, values):
                if (len(units) == 1 and len(units[0]) < 16 and label in VALUE_LABELS
                        and re.search(r"\d", value) and units[0] not in value):
                    label += "（" + units[0] + "）"
                fields.append(label + ": " + value if label and value else value)
            values = fields
        yield location + " 第%d行" % i, " | ".join(values)


def _blocks(root, location, warnings):
    tags = {_tag(n) for n in root.iter()}
    if tags & OBJECTS:
        warnings.add(location + " 含图像、图表、公式或嵌入对象，需对照原件复核")
    if tags & {"del", "ins", "moveFrom", "moveTo", "AlternateContent"}:
        warnings.add(location + " 含修订或备用内容，需核对生效版本")
    p = t = 0
    for node in _children(root, {"p", "tbl"}):
        if _tag(node) == "tbl":
            t += 1
            yield from _rows(node, location + " 表%d" % t, warnings)
        else:
            p += 1
            text = _text(node)
            if text:
                yield location + " 第%d段" % p, text


def _number(name):
    return int(re.search(r"(\d+)\.xml$", name)[1])


def _ppt_parts(names, xml):
    slides = sorted((p for p in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", p)),
                    key=lambda path: (_number(path), path))
    require(slides, "未找到幻灯片正文")
    # Slide IDs and the order in the presentation can differ after rearranging pages.
    manifest, rels = "ppt/presentation.xml", "ppt/_rels/presentation.xml.rels"
    if manifest in names and rels in names:
        targets = {r.get("Id"): r.get("Target", "") for r in xml(rels)
                   if r.get("Type", "").endswith("/slide") and r.get("TargetMode") != "External"}
        ids = [v for n in xml(manifest).iter() if _tag(n) == "sldId"
               for k, v in n.attrib.items() if k.endswith("}id")]
        ordered = [v.lstrip("/") if v.startswith("/") else "ppt/" + v
                   for v in (targets.get(r, "") for r in ids)]
        require(len(ordered) == len(slides) and set(ordered) == set(slides),
                "幻灯片清单与文件内容不符，请核对原件")
        slides = ordered
    for i, path in enumerate(slides, 1):
        yield path, "幻灯片%d (slide%d.xml)" % (i, _number(path))
    for path in sorted(names):
        if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", path):
            yield path, "演讲备注部件%d" % _number(path)


def _office(ext, data, warnings):
    with ZipFile(BytesIO(data)) as archive:
        names = set(archive.namelist())
        require(len(names) == len(archive.infolist()), "Office 压缩包成员重名")
        require(all(not p.startswith("/") and ".." not in p.split("/") and "\\" not in p
                    and ":" not in p for p in names), "压缩包成员路径不合法")
        remaining = verify.MAX_SIZE

        def xml(part):
            nonlocal remaining
            require(part in names, "缺少 " + part)
            info = archive.getinfo(part)
            require(info.file_size <= remaining, "解压后的 XML 超过总量限制")
            remaining -= info.file_size
            raw = archive.read(info)
            require(b"<!DOCTYPE" not in raw.replace(b"\x00", b"").upper(), "不支持含 DTD 的 XML")
            return ET.fromstring(raw)

        if any(re.match(r"(word|ppt)/(media|charts|diagrams|embeddings)/.", p) for p in names):
            warnings.add("包含媒体、图表或附件，文本索引未覆盖其中的视觉信息")
        if ext == ".docx":
            parts = [("word/document.xml", "正文")]
            labels = {"header": "页眉", "footer": "页脚", "endnotes": "尾注",
                      "footnotes": "脚注", "comments": "批注"}
            for path in sorted(names):
                match = re.fullmatch(r"word/(header|footer|endnotes|footnotes|comments)(\d*)\.xml", path)
                if match:
                    parts.append((path, labels[match[1]] + match[2]))
        else:
            parts = _ppt_parts(names, xml)
        for path, location in parts:
            yield from _blocks(xml(path), location, warnings)


def _parse(name, path, warnings):
    ext = Path(name).suffix.lower()
    require(ext in TEXT or ext in (".docx", ".pptx"), "暂不支持此格式，请提供可核对的文本原件")
    data = blob(checked(path))
    require(data, "原件为空")
    if ext in TEXT:
        text = data.decode("utf-8-sig")
        require("\x00" not in text, "需要 UTF-8 纯文本")
        if re.search(r"!\[[^\]\n]{0,2048}\]\s*[\[(]|<img\b", text, re.I):
            warnings.add("包含图片引用，需单独核对图片内容")
        lines = (("第%d行" % i, s.strip()) for i, s in enumerate(StringIO(text, newline=None), 1) if s.strip())
    else:
        lines = _office(ext, data, warnings)
    return digest(data), lines


def build_index(sources):
    """Number nonblank text lines, Office paragraphs and rows in supplied file order."""
    require(isinstance(sources, dict) and sources, "未登记原始资料")
    result = {"sources": {}, "units": [], "warnings": []}
    units = result["units"]
    remaining = verify.MAX_SIZE
    for name, path in sources.items():
        require(isinstance(name, str) and name and not Path(name).is_absolute()
                and not any(c in name for c in ("\\", ":", "\x00"))
                and Path(path) == verify.ROOT / name, "索引文件与项目相对路径不符")
        warnings = set()
        start = len(units)
        try:
            fingerprint, lines = _parse(name, Path(path), warnings)
            for location, text in lines:
                require(len(units) < 50000, "超过 50000 个索引单元，请按章节拆分")
                remaining -= len(text.encode("utf-8"))
                require(remaining >= 0, "索引文本总量超过限制，请按章节拆分")
                units.append(dict(id="SRC-%04d" % (len(units) + 1), source=name,
                                  location=location, text=text))
            require(len(units) > start, "无可索引正文，扫描件或图像需先补录可核对的文字")
        except (OSError, ValueError, ET.ParseError, BadZipFile, RuntimeError,
                LookupError, EOFError, CompressionError) as exc:
            raise ValueError("%s 解析失败：%s" % (name, exc)) from exc
        result["sources"][name] = fingerprint
        result["warnings"].extend(name + " " + message for message in sorted(warnings))
    return result
