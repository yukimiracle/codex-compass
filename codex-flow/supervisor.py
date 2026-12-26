# Modified for Codex Compass 3D. Include change and scope records in fast checks.
"""Task-local change detection and bounded history. Verification stays in flow.py."""
import json
from i18n import tr
from datetime import datetime, timezone

from verify import checked, digest, item, project_file, read_json, write_json

EVERY = 8
KEEP = 32
EVENTS = {"SessionStart", "PostToolUse", "UserPromptSubmit", "Stop", "checkpoint",
          "note", "start", "attach", "submit", "check", "index", "review", "preflight"}
WATCH = ("spec.json", "baseline.json", "source_index.json", "extraction_a.json",
         "extraction_b.json", "reviews.json", "final_audit.json", "direction.json",
         "workspace_links.json", "mainline_state.json", "workspace_origin.json")


def _fingerprint(name):
    """Use metadata only as a fast filter. A check always reads the real files."""
    from traceability import source_path
    import lessons
    folder = item(name)
    paths = {checked(folder / leaf) for leaf in WATCH}
    spec = read_json(folder / "spec.json") if (folder / "spec.json").exists() else {}
    sources = spec.get("sources", [])
    if not sources and (folder / "source_index.json").exists():
        sources = read_json(folder / "source_index.json")["sources"]
    paths.update(source_path(name, p) for p in sources)
    paths.update(project_file(p) for p in {row["file"] for row in spec.get("requirements", [])})
    for test in spec.get("tests", []):
        paths.update(project_file(p) for p in test["files"])
        paths.add(checked(folder / ("test-" + test["id"] + ".json")))
    records = []
    for p in sorted(paths):
        try:
            s = p.stat()
            records.append((str(p), s.st_mtime_ns, s.st_ctime_ns, s.st_size, s.st_ino))
        except FileNotFoundError:
            records.append((str(p), None))
    guards = sorted(row["id"] for row in lessons.active() if row["forbid"])
    return digest(json.dumps([records, guards]).encode())


def _load(path):
    try:
        return read_json(path)
    except (OSError, ValueError):
        return {}


def changed(name):
    """Do not consume changes until observe() records a completed verification."""
    try:
        path = checked(item(name) / "supervision.json")
        old = _load(path)
        if not old.get("watch") or old["watch"] != _fingerprint(name):
            return True
        old["tools"] = old.get("tools", 0) + 1
        if old["tools"] >= EVERY:
            return True
        write_json(path, old)
        return False
    except (OSError, ValueError, KeyError, TypeError):
        return True


def observe(name, report, event, level="strict"):
    """Only explicit attempts accrue failures. Missing work during drafting is normal."""
    path = checked(item(name) / "supervision.json")
    old = _load(path)
    event = event if event in EVENTS else "other"
    if level not in ("light", "standard", "strict", "engineering"):
        level = "strict"
    alerts = []
    try:
        watch = _fingerprint(name)
    except (OSError, ValueError, KeyError, TypeError):
        watch = None
        alerts.append(tr("监督记录无法核对文件变化，下次将重新验收。", "Cannot verify file changes. Rechecking on the next event."))

    previous = old.get("statuses", {})
    error = bool(report.get("error"))
    draft = bool(report.get("draft"))
    rows = report.get("results", [])
    current = previous if error else {r["id"]: r["status"] for r in rows}
    regressions = sorted(k for k, v in previous.items()
                         if v == "pass" and current.get(k) in ("fail", "review"))
    if previous:
        regressions.extend(k for k,v in current.items()
                           if k.startswith("@L-") and k not in previous and v == "fail")
    pending = set(old.get("pending", []))
    pending.intersection_update(current)
    recovered = sorted(k for k in pending if current.get(k) == "pass")
    pending.difference_update(recovered)
    pending.update(regressions)
    if error:
        alerts.append(tr("无法核验任务，请检查原件、基线及复核文件。保留上次验收状态。", "Verification unavailable. Check originals, baseline and reviews. Previous status retained."))
    if regressions:
        alerts.append(tr("已通过项回退：", "Previously passing checks regressed: ") +
                      tr("、", ", ").join(regressions[:8]) + tr("。请检查修改并复验。", ". Inspect and recheck."))

    # Compare failed checks and their evidence, independent of translated diagnostics.
    failed = sorted((r["id"], r.get("sha256"), r.get("file")) for r in rows
                    if r["status"] == "fail" and r["id"] != "@DIRECTION")
    # Never log prompts, source text or evidence.
    signature = ""
    if failed and not draft and not error:
        evidence = []
        if any(row[0] == "@AUDIT" for row in failed):
            evidence = sorted((r["id"], r.get("sha256")) for r in rows if "file" in r)
            audit = checked(item(name) / "final_audit.json")
            if audit.is_file():
                evidence.append(("@AUDIT", digest(audit.read_bytes())))
        signature = digest(json.dumps([failed, evidence]).encode())
    attempts = old.get("attempts", 0) if signature and signature == old.get("failure") else 0
    explicit = event in ("checkpoint", "submit")
    if explicit and signature:
        attempts += 1
        pending.update(row[0] for row in failed)
    if attempts >= 2 and explicit:
        alerts.append(tr("相同检查已连续失败，暂停重复尝试，核对依据和失败原因后换一种修复方法。", "Repeated failure. Stop retrying. Inspect evidence and try a different fix."))

    # Count unchanged stage checkpoints only. Reads, waiting for review and tool
    # traffic alone cannot establish that a task has stalled.
    stagnant = old.get("stagnant", 0)
    if not signature or pending != set(old.get("pending", [])) or current != previous:
        stagnant = 0
    elif event in ("note", "checkpoint"):
        stagnant += 1
    if stagnant == 3 and event in ("note", "checkpoint"):
        alerts.append(tr("连续三个阶段检查未见验收进展，请核对未完成项、依赖与下一步。", "Three checkpoints without progress. Recheck pending items, dependencies and next steps."))

    status = "error" if error else "draft" if draft else "passed" if report.get("passed") else "open"
    history = old.get("history", [])[-(KEEP-1):]
    history.append(dict(time=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        event=event, level=level, status=status, passed=list(current.values()).count("pass"),
                        total=len(current), regressions=regressions[:8], recovered=recovered[:8],
                        attempts=attempts, stagnant=stagnant))
    write_json(path, dict(watch=watch if not error else None, tools=0, statuses=current,
                          pending=sorted(pending), failure=signature, attempts=attempts,
                          stagnant=stagnant, history=history))
    return dict(alerts=alerts, regressions=regressions, repeated=attempts >= 2, recovered=recovered)
