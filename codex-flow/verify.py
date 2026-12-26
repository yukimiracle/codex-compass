# Modified for Codex Compass 3D. Specs describe expected tests and never execute them.
"""Deterministic checks and task baseline validation."""
import hashlib
import ntpath
import json
from i18n import tr
import os
from pathlib import Path, PureWindowsPath
import re
import tempfile
import time
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ROOT / "work-items"
LOCAL = ROOT / "codex-flow" / ".local"
MAX_SIZE = 64 * 1024 * 1024


def require(ok, why):
    if not ok:
        raise ValueError(why)


def reserved(name):
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(name)
    return PureWindowsPath(name).is_reserved()


def identifier(name):
    require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][\w-]{0,63}", name)
            and not reserved(name), "编号需为字母或数字开头、最多64位的安全名称")
    return name


def checked(path):
    """Do not traverse symlinks/junctions when reading or writing project state."""
    relative = path.relative_to(ROOT)
    require(".." not in relative.parts and path.resolve() == path,
            "项目路径越界或经过链接：" + str(relative))
    return path


def item(name):
    return checked(ITEMS / identifier(name))


def project_file(name):
    require(isinstance(name, str) and name.strip() and "\\" not in name
            and not PureWindowsPath(name).drive and ":" not in name and "\0" not in name
            and all(p and p == p.rstrip(" .") and not reserved(p)
                    for p in name.split("/")), "文件须为用 / 分隔的项目相对路径")
    require(name.split("/")[0].lower() not in (".git", ".codex", "codex-flow", "work-items"),
            "请将交付物与验收记录分开存放")
    return checked(ROOT / name)


def read_json(path):
    checked(path)
    require(path.stat().st_size <= MAX_SIZE, "状态或规格文件过大")
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "JSON 中存在重复键：" + path.name)
        return result
    value = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    require(isinstance(value, dict), "文件必须是 JSON 对象：" + path.name)
    return value


def write_json(path, value):
    checked(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        for attempt in range(6):
            try:
                os.replace(tmp.name, path)
                break
            except OSError as exc:
                # Windows readers can temporarily prevent atomic replacement.
                if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == 5:
                    raise
                time.sleep(0.04 * 2**attempt)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def blob(path):
    checked(path)
    require(path.is_file() and path.stat().st_size <= MAX_SIZE, "文件不存在、不是文件或超过64 MiB")
    return path.read_bytes()


def text_of(name, data):
    from io import BytesIO
    ext = Path(name).suffix.lower()
    if ext not in (".docx", ".pptx"):
        return data.decode("utf-8-sig")
    tag = ("{http://schemas.openxmlformats.org/" +
           ("wordprocessingml/2006/main}" if ext == ".docx" else "drawingml/2006/main}"))
    with ZipFile(BytesIO(data)) as z:
        parts = (["word/document.xml"] if ext == ".docx" else
                 [p for p in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", p)])
        require(parts and sum(z.getinfo(p).file_size for p in parts) <= MAX_SIZE, "Office 正文缺失或过大")
        paragraphs = []
        for part in parts:
            xml = z.read(part)
            require(b"<!DOCTYPE" not in xml.upper(), "不支持含 DTD 的 XML")
            for p in ET.fromstring(xml).iter(tag + "p"):
                paragraphs.append("".join(t.text or "" for t in p.iter(tag + "t")))
        return "\n".join(paragraphs)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def specification(name):
    path = item(name) / "spec.json"
    spec = read_json(path)
    require(set(spec) <= {"goal", "constraints", "sources", "requirements", "coverage", "parse_review",
                          "work_roots", "tests", "permissions"}, "规格字段错误，请对照 example.json")
    require(nonempty(spec.get("goal")), "缺少目标 goal")
    for key in ("constraints", "sources"):
        values = spec.get(key, [])
        require(isinstance(values, list) and all(map(nonempty, values)), key + " 应为字符串列表")
    rows = spec.get("requirements")
    require(isinstance(rows, list) and rows, "至少需要一条可验收的需求")
    ids = set()
    for row in rows:
        require(isinstance(row, dict) and nonempty(row.get("criterion")), "每项需求须写明 criterion")
        rid = identifier(row.get("id"))
        require(rid not in ids, "编号重复：" + rid)
        ids.add(rid)
        project_file(row.get("file"))
        kind = row.get("check")
        require(kind in ("contains", "excludes", "manual"), "未知检查方式：" + rid)
        allowed = {"id", "criterion", "file", "check"}
        if kind != "manual":
            allowed.add("terms")
            terms = row.get("terms")
            require(isinstance(terms, list) and terms and all(map(nonempty, terms)), rid + " 检查词为空")
        require(set(row) == allowed, "需求字段错误：" + rid)
    import workspace3d
    workspace3d.validate(spec)
    from traceability import source_path
    sources = {p: digest(blob(source_path(name, p))) for p in spec.get("sources", [])}
    require(len(sources) == len(spec.get("sources", [])), "原始资料清单重复")
    return spec, {"spec": digest(path.read_bytes()), "sources": sources}


def frozen(name, details=None):
    spec, stamp = specification(name)
    baseline = read_json(item(name) / "baseline.json")
    if "trace" in baseline or "coverage" in spec or (item(name) / "source_index.json").exists():
        from traceability import freeze_trace
        stamp["trace"] = freeze_trace(name, spec, stamp, details=details)
    if "direction" in baseline:
        from direction import anchor
        stamp["direction"] = anchor(name, stamp["spec"])
    require(baseline == stamp,
            "规格或原始输入已改变。请核对差异，获用户确认后创建新版本任务，勿覆盖基线")
    return spec, stamp


def evaluate(name, save=False):
    details = {}
    spec, stamp = frozen(name, details)
    folder = item(name)
    reviews = folder / "reviews.json"
    evidence = read_json(reviews) if reviews.is_file() else {}
    rows, files = [], {}
    for r in spec["requirements"]:
        path, rid, kind = r["file"], r["id"], r["check"]
        row = dict(id=rid, file=path, status="fail", reason="")
        rows.append(row)
        try:
            if path not in files:
                data = blob(project_file(path))
                require(data, tr("空交付物", "Empty deliverable"))
                entry = files[path] = {"sha256": digest(data)}
                if ("trace" in stamp or Path(path).suffix.lower() in (".docx", ".pptx") or
                        any(x["file"] == path and x["check"] != "manual" for x in spec["requirements"])):
                    try:
                        entry["text"] = text_of(path, data)
                    except Exception as exc:
                        entry["error"] = str(exc) or type(exc).__name__
            row["sha256"] = files[path]["sha256"]
            if "error" in files[path]:
                raise ValueError(files[path]["error"])
            if kind == "manual":
                review = evidence.get(rid, {})
                if (review.get("sha256") == row["sha256"] and review.get("spec") == stamp["spec"]
                        and nonempty(review.get("evidence"))):
                    row.update(status="pass", reason=tr("已记录复核", "Review recorded"), review=review)
                else:
                    row.update(status="review", reason=tr("待复核或文件已改变", "Review pending or file changed"))
            else:
                text = files[path]["text"]
                require(text.strip(), tr("正文为空", "Empty content"))
                wrong = [s for s in r["terms"] if (s in text) != (kind == "contains")]
                if wrong:
                    row["reason"] = (tr("缺少 ", "Missing ") if kind == "contains" else tr("仍含 ", "Still contains ")) + repr(wrong)[:180]
                else:
                    row.update(status="pass", reason=tr("正文检查通过", "Content check passed"))
        except FileNotFoundError:
            row["reason"] = tr("未找到交付物", "Deliverable not found")
        except Exception as exc:
            row["reason"] = str(exc)[:200] or type(exc).__name__
    report = dict(task=name, baseline=stamp, results=rows, version="2.0")
    if "trace" in stamp:
        from traceability import completion
        trace = completion(name, stamp, files, rows, details, save)
        report.update(version="2.5", trace=trace)
        rows.append(dict(id="@AUDIT", status="pass" if trace["passed"] else "fail",
                         reason=tr("终审覆盖通过", "Source audit passed") if trace["passed"] else trace["audit_errors"][0]))
    report["passed"] = all(x["status"] == "pass" for x in rows)
    return report
