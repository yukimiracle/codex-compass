"""Local change inventory and version-bound test receipts. Never execute a spec command."""
import os
from pathlib import Path
import stat

import activity
import verify
from i18n import tr
from traceability import fingerprint
from verify import (checked, item, blob, digest, identifier, nonempty, read_json,
                    write_json, require, project_file)

_SKIP = {".git", ".hg", ".svn", "__pycache__", ".venv", "venv", "node_modules",
         ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".gradle", ".next",
         "build", "dist", "coverage", "target", ".cache"}
_MAX = 30000


def validate(spec):
    by_id = {r["id"]: r for r in spec["requirements"]}
    tests = spec.get("tests", [])
    require(isinstance(tests, list), "tests 须为数组")
    seen, commands = set(), set()
    for row in tests:
        require(isinstance(row, dict) and set(row) == {"id", "requirement", "files", "command"},
                "tests 需 id、requirement、files、command")
        tid = identifier(row["id"]).casefold()
        require(tid not in seen and row["requirement"] in by_id, "测试编号重复或关联需求无效")
        seen.add(tid)
        files, cmd = row["files"], row["command"]
        require(isinstance(files, list) and files and all(map(nonempty, files))
                and len(set(files)) == len(files), "列出测试及其依赖文件")
        for path in files:
            project_file(path)
        require(nonempty(cmd) and len(cmd) <= 1000 and cmd == cmd.strip()
                and not any(c in cmd for c in ";&|\r\n<>") and cmd not in commands
                and activity.features({"tool_name":"Bash","tool_input":{"command":cmd}})["kind"] == "evaluate",
                "需登记唯一可识别的单条测试命令。禁止复合命令")
        commands.add(cmd)
    if "work_roots" in spec:
        roots = spec["work_roots"]
        require(isinstance(roots, list) and roots and all(map(nonempty, roots)), "work_roots 须为非空相对目录清单")
        paths = [project_file(r) for r in roots]
        require(len(set(paths)) == len(paths) and not any(p in q.parents for p in paths for q in paths),
                "工作目录须互不重叠")


def _inventory(spec):
    """Bounded metadata scan, no traversal through linked directories or VCS tools."""
    roots = [project_file(r) for r in spec.get("work_roots", [])] or [verify.ROOT]
    pending, result, count = list(roots), {}, 0
    while pending:
        base = pending.pop()
        if not base.exists():
            continue
        require(base.is_dir(), "work_roots 只能指定目录")
        with os.scandir(base) as entries:
            for entry in entries:
                leaf = entry.name.casefold()
                if (base == verify.ROOT and leaf in ("work-items", "codex-flow", ".codex")) or leaf in _SKIP:
                    continue
                count += 1
                require(count <= _MAX, "工作清单超过 30000 项，请在 spec.work_roots 中限定工作目录后建立新版本")
                info = entry.stat(follow_symlinks=False)
                linked = (stat.S_ISLNK(info.st_mode) or
                          getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                path = Path(entry.path)
                if linked:
                    continue
                if stat.S_ISDIR(info.st_mode):
                    pending.append(path)
                elif stat.S_ISREG(info.st_mode) and not leaf.endswith((".pyc", ".pyo")):
                    rel = path.relative_to(verify.ROOT).as_posix()
                    result[rel] = [info.st_size, info.st_mtime_ns, info.st_ino]
    return result


def begin(name, spec):
    validate(spec)
    initial = {"files": _inventory(spec), "roots": spec.get("work_roots", ["."])}
    write_json(item(name) / "workspace_origin.json", initial)
    return fingerprint(initial)


def _read(name, leaf):
    path = checked(item(name) / leaf)
    return read_json(path) if path.exists() else {}


def _inputs(spec, test):
    files = set(test["files"])
    files.update(r["file"] for r in spec["requirements"] if r["id"] == test["requirement"])
    try:
        return fingerprint({p: digest(blob(project_file(p))) for p in sorted(files)})
    except (ValueError, OSError):
        return None


def observe_test(name, key, event):
    """A pass needs matching pre/post events, exit code zero and unchanged inputs."""
    if not name or event.get("tool_name") != "Bash" or activity.features(event)["kind"] != "evaluate":
        return False
    data = event.get("tool_input", {})
    command = data.get("command") or data.get("cmd")
    if not isinstance(command, str) or not command.strip():
        return False
    if not (item(name) / "baseline.json").exists():
        return False
    spec, stamp = verify.frozen(name)
    test = next((t for t in spec.get("tests", []) if t["command"] == command.strip()), None)
    pre = event["hook_event_name"] == "PreToolUse"
    response = event.get("tool_response")
    code = response.get("exit_code") if isinstance(response, dict) else None
    code = code if type(code) is int else None
    if not test:
        if pre or code is None:
            return False
        # Unregistered suites are advisory. Keep digests only, never tool arguments or output.
        failed = _read(name, "test_advice.json")
        ref = digest(command.strip().encode())[:20]
        if code:
            failed[ref] = True
        elif not failed.pop(ref, None):
            return False
        write_json(item(name) / "test_advice.json", dict(list(failed.items())[-32:]))
        return True
    base = verify.ROOT / (event.get("cwd") or ".")
    directories = [base / data[k] for k in ("cwd", "workdir") if data.get(k)] or [base]
    if any(path.resolve() != verify.ROOT for path in directories):
        return False
    leaf = "test-" + test["id"] + ".json"
    ref = fingerprint([key, event.get("tool_use_id"), stamp["spec"]])
    record = dict(inputs=_inputs(spec, test), invocation=ref, spec=stamp["spec"], status="running")
    if not pre:
        old = _read(name, leaf)
        paired = old == record and bool(record["inputs"])
        record.update(exit_code=code, status="pass" if paired and code == 0 else
                      "fail" if code is not None and code != 0 else "unverified")
    write_json(item(name) / leaf, record)
    return True


def _tests(name, spec, spec_hash):
    out = []
    for t in spec.get("tests", []):
        receipt = _read(name, "test-" + t["id"] + ".json")
        status = receipt.get("status", "missing")
        current = _inputs(spec, t)
        if status == "pass" and (not current or receipt.get("spec") != spec_hash
                                 or receipt.get("inputs") != current or receipt.get("exit_code") != 0):
            status = "stale"
        out.append(dict(id=t["id"], requirement=t["requirement"], status=status,
                        inputs=current, exit_code=receipt.get("exit_code")))
    return out


def verified_origin(name, state):
    """Check the original inventory independently of the current working tree."""
    anchor = state["origin"].get("workspace")
    if not anchor:
        return None  # Tasks frozen before 3D have no inventory.
    origin = _read(name, "workspace_origin.json")
    require(fingerprint(origin) == anchor, "工作清单基线已失效，请恢复原有清单")
    return origin


def packet(name, spec, state):
    """Stable inputs for direction reviews, including edits outside declared deliverables."""
    origin = verified_origin(name, state)
    if origin is None:
        return {}
    old, current = origin["files"], _inventory(spec)
    outputs = {r["file"] for r in spec["requirements"]}
    linked = {p for t in spec.get("tests", []) for p in t["files"]}
    links = _read(name, "workspace_links.json")
    delta = []
    for path in sorted((old.keys() | current.keys()) - outputs):
        if current.get(path) == old.get(path):
            continue
        kind = "removed" if path not in current else "added" if path not in old else "modified"
        token = fingerprint([path, kind, current.get(path)])
        link = links.get(path, {})
        row = dict(path=path, kind=kind, token=token, relation="test" if path in linked else "unknown")
        if link.get("token") == token:
            row.update(relation=link["relation"], evidence=link["evidence"])
        delta.append(row)
    return dict(changes=delta, tests=_tests(name, spec, state["spec"]),
                optional_failures=len(_read(name, "test_advice.json")))


def _counts(data):
    unassigned = sum(c["relation"] == "unknown" for c in data.get("changes", []))
    return dict(unassigned=unassigned, associated=len(data.get("changes", [])) - unassigned,
                failed_tests=sum(t["status"] != "pass" for t in data.get("tests", [])))


def summary(name):
    return _counts(_read(name, "workspace.json") if name else {})


def apply_gate(name, report, spec, state, save=True):
    data = packet(name, spec, state)
    if not data:
        return data
    if save:
        write_json(item(name) / "workspace.json", data)
    counts = _counts(data)
    report["workspace"] = dict(counts, optional_failures=data["optional_failures"], tests=data["tests"])
    def failure(key, reason):
        report["passed"] = False
        report["results"].append(dict(id=key, status="fail", reason=reason))
    if counts["unassigned"]:
        failure("@WORKSPACE", tr("存在未关联改动，用 workspace 核对归属", "Review unmapped changes with workspace"))
    for test in data["tests"]:
        if test["status"] != "pass":
            failure("@TEST-" + test["id"], test["requirement"] + " " + test["status"])
    return data


def add_cli(sub):
    parser = sub.add_parser("workspace", help="查看改动与测试证据，或逐项说明改动归属")
    ops = parser.add_subparsers(dest="operation")
    for op in ("relate", "external"):
        cmd = ops.add_parser(op)
        cmd.add_argument("path")
        if op == "relate":
            cmd.add_argument("--requirement", required=True)
        cmd.add_argument("--evidence", required=True)


def command(name, args):
    import direction
    require(name, "请先关联任务")
    spec, stamp = verify.frozen(name)
    state, _ = direction._load(name, stamp["spec"])
    data = packet(name, spec, state)
    require(data, "该旧版任务没有工作清单基线，请新建版本")
    if args.operation:
        require(nonempty(args.evidence) and len(args.evidence) <= 500, "需要简明归属依据")
        rel = "external"
        if args.operation == "relate":
            require(args.requirement in {r["id"] for r in spec["requirements"]}, "无此需求")
            rel = "requirement:" + args.requirement
        row = next((c for c in data["changes"] if c["path"] == args.path), None)
        require(row, "未找到该路径的改动")
        links = _read(name, "workspace_links.json")
        links[args.path] = dict(token=row["token"], relation=rel, evidence=args.evidence)
        write_json(item(name) / "workspace_links.json", links)
        data = packet(name, spec, state)
    write_json(item(name) / "workspace.json", data)
    return data
