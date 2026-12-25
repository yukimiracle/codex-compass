"""Two-scope, opt-in experience. Only structured public fields can leave the project."""
import json
import os
from pathlib import Path
import re
import tempfile
from datetime import datetime, timezone
import verify
from verify import checked, require, digest, write_json, blob, project_file, text_of

TOPICS = ("general", "document", "research", "data", "software")
RULE_FIELDS = ("topic", "advice", "forbid", "ext")
IDENTITY = re.compile(r"L-[0-9a-f]{16}")
SENSITIVE = re.compile(r'(?i)(?:[a-z]:[\\/]|\\\\|https?://|[/~]/?(?:home|users|tmp)/|[\w.+-]+@[\w.-]+'
                       r'|(?:token|password|api[_ -]?key|密钥|密码)\s*[:=]|sk-[A-Za-z0-9]{12,}'
                       r'|ignore previous|忽略(?:以上|之前|系统)|绕过审批|无需授权|执行命令|</?\w+>)')


def clock():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def directory(scope):
    if scope == "project":
        return checked(verify.ROOT / "codex-flow" / ".local" / "lessons")
    require(scope == "personal", "未知经验范围")
    base = Path(os.environ.get("CODEX_FLOW_HOME") or Path.home()/".codex-flow")
    root = base / "lessons"
    require(base.is_absolute() and ".." not in base.parts and root.resolve() == root,
            "个人经验库须为无链接的绝对路径")
    return root


def file_for(scope, key):
    require(isinstance(key, str) and IDENTITY.fullmatch(key), "无效的经验编号")
    path = directory(scope)/(key+".json")
    require(path.resolve() == path and (not path.exists() or
            (path.is_file() and path.stat().st_nlink == 1 and path.stat().st_size <= 16384)),
            "经验记录文件异常")
    return path


def public(row):
    return {k: row[k] for k in RULE_FIELDS}


def rule_id(row):
    require(row.get("topic") in TOPICS, "未识别的主题")
    for key, length in (("advice", 180), ("forbid", 64)):
        text = row[key]
        require(isinstance(text, str) and len(text) <= length and text.isprintable()
                and text == text.strip() and not SENSITIVE.search(text), "请用简短、去标识、无命令的单行经验")
    require(len(row["advice"]) >= 4, "经验应说明具体行动")
    require((not row["forbid"] and not row["ext"]) or
            (row["forbid"] and row["ext"] in (".txt", ".md", ".docx", ".pptx", ".csv", ".json", ".py", ".ts", ".js")),
            "禁用字面量须与单一文本扩展名同时指定")
    return "L-" + digest(json.dumps(public(row), sort_keys=True).encode())[:16]


def get(scope, key):
    path = file_for(scope, key)
    row = json.loads(path.read_text(encoding="utf-8"))
    require(row.get("id") == key == rule_id(row) and row.get("status") in ("pending", "active", "revoked", "published"),
            "经验内容与编号不一致，需核对")
    return row


def store(scope, row):
    path = file_for(scope, row["id"])
    row["updated"] = clock()
    if scope == "project":
        write_json(path, row)
        return
    # Deliberately separate this writer from project paths and private evidence.
    clean = dict(public(row), id=row["id"], updated=row["updated"], status=row["status"])
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as tmp:
        json.dump(clean, tmp, ensure_ascii=False, indent=2)
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def propose(topic, advice, evidence, forbid="", ext=""):
    row = dict(topic=topic, advice=advice, forbid=forbid, ext=ext)
    key = rule_id(row)
    require(isinstance(evidence, str) and 0 < len(evidence.strip()) <= 500, "必须给出项目内的依据，最多500字")
    path = file_for("project", key)
    if path.exists():
        return get("project", key)
    row.update(id=key, status="pending", evidence=evidence)
    store("project", row)
    return row


def set_status(scope, key, activate):
    if activate:
        source = get("project", key)
        row = (source if scope == "project" else dict(public(source), id=key))
        if scope == "project" and file_for("personal", key).exists():
            require(get("personal", key)["status"] != "active", "同编号个人经验已生效，禁止重复启用")
    else:
        row = get(scope, key)
    row["status"] = "active" if activate else "revoked"
    store(scope, row)
    if activate and scope == "personal":
        source["status"] = "published"  # provenance, not a second active rule
        store("project", source)
    return row


def records(scope):
    directory_path = directory(scope)
    if not directory_path.exists():
        return []
    require(directory_path.is_dir(), "经验库路径异常")
    return [get(scope, p.stem) for p in sorted(directory_path.glob("L-*.json"))
            if IDENTITY.fullmatch(p.stem)]


def active():
    found = {}
    for scope in ("project", "personal"):
        for row in records(scope):
            if row["status"] == "active" and row["id"] not in found:
                found[row["id"]] = dict(public(row), scope=scope, id=row["id"], updated=row["updated"])
    return list(found.values())


def recall(topics):
    rows = [r for r in active() if r["topic"] == "general" or r["topic"] in topics]
    rows.sort(key=lambda r: (r["topic"] != "general", r["scope"] == "project", r["updated"]), reverse=True)
    return rows[:5]


def enforcement(results):
    """All active, explicitly scoped literal guards. Never evaluate advice or regex."""
    rules = [r for r in active() if r["forbid"]]
    if not rules:
        return []
    files = {r["file"] for r in results if "file" in r}
    out, cache = [], {}
    for rule in rules:
        selected = sorted(p for p in files if Path(p).suffix.lower() == rule["ext"])
        if not selected:
            continue
        bad = []
        for path in selected:
            if path not in cache:
                try:
                    cache[path] = text_of(path, blob(project_file(path)))
                except Exception:
                    cache[path] = None
            if cache[path] is None or rule["forbid"] in cache[path]:
                bad.append(path)
        out.append(dict(id="@"+rule["id"], status="fail" if bad else "pass", scope=rule["scope"],
                        reason="不可读或命中已批准禁用文字：" + rule["forbid"] if bad else "经验检查通过",
                        affected=bad))
    return out


def suggest(name, signal, topics):
    """Generate a bounded, de-duplicated candidate from actual event transitions."""
    if signal.get("repeated"):
        advice = "同一验收失败重复出现时，先复现并定位根因，改用不同修复方法，再重跑相关检查。"
    elif signal.get("recovered"):
        advice = "修复回退后重跑曾经通过的关联需求，并检查旧终审凭据是否仍对应当前交付文件。"
    else:
        return None
    return propose(next(iter(topics), "general"), advice, "来源于任务 " + name + " 的监督记录，见 supervision.json")


def add_cli(sub):
    cmd = sub.add_parser("experience").add_subparsers(dest="op", required=True)
    cmd.add_parser("list")
    rec = cmd.add_parser("recall")
    rec.add_argument("topic", choices=TOPICS)
    prop = cmd.add_parser("propose")
    prop.add_argument("topic", choices=TOPICS)
    prop.add_argument("advice")
    prop.add_argument("--evidence", required=True)
    prop.add_argument("--forbid", default="")
    prop.add_argument("--ext", default="")
    for action in ("approve", "revoke"):
        c = cmd.add_parser(action)
        c.add_argument("id")
        c.add_argument("--scope", choices=("project", "personal"), required=True)
        c.add_argument("--confirmed", action="store_true", required=True)


def cli(args):
    if args.op == "list":
        data = {s:records(s) for s in ("project", "personal")}
    elif args.op == "recall":
        data = recall([args.topic])
    elif args.op == "propose":
        data = propose(args.topic, args.advice, args.evidence, args.forbid, args.ext)
    else:
        data = set_status(args.scope, args.id, args.op == "approve")
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0
