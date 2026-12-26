"""Task checkpoints and explicit changes. Classify prompts in memory only."""
import re
import time
from contextlib import contextmanager
from datetime import datetime, timezone

import direction
import i18n
import outline
from routing import normalized
from traceability import checked_index, fingerprint
from verify import checked, frozen, item, nonempty, read_json, require, write_json


# A prohibition is a turn-level restriction, not consent to rewrite a requirement.
_NO = re.compile(
    r"禁止|不允许|暂不|暂时不|不要|不得|不能|不用|无需|不准|先不|避免|(?<![分区类识级特])别再?|不做|不运行|不执行|暂停|停用|不(?=训练|部署|上线|批量|微调|改动|修改|改代码|改文件)|"
    r"\b(?:do not|must not|should not|can not|no|never|without|avoid|skip|stop|pause|hold off on)\b")
_FAMILIES = {
    "train": r"训练(?!数据|集)|微调|\b(?:re)?train(?:ing)?\b(?! (?:data|set|schedule|station))|"
             r"\bfine[ -]?tun(?:e|ing)\b",
    "dataset": r"训练集|数据集|训练数据|\b(?:data[ -]?sets?|training (?:data|sets?))\b",
    "bulk": r"批量|跑批|全量(?:推理|生成|渲染)|\b(?:batch(?:es|ing)?|bulk)\b",
    "deploy": r"部署|上线|发布到生产|\b(?:re)?deploy(?:ment|ing|s)?\b|\b(?:go live|release to production)\b",
    "edit": r"(?:修改|改动?|编辑|动|写入|更改)(?:任何|项目|这些|我的|现有)?(?:文件|代码|源码)|"
            r"(?:做|进行)?任何(?:改动|修改)|"
            r"\b(?:(?:edit|modify|change|touch|write|alter)(?: (?:any|the|my|source|project))? "
            r"(?:code|files?)|(?:make )?(?:any )?(?:changes?|edits?|writes?))\b"
}
_READ = re.compile(
    r"只读(?!接口|字段|权限|模式切换)|(?:只|仅)(?:需|需要)?(?:分析|回答|讨论|查看|解释|汇报)|"
    r"\bread[ -]?only\b|\b(?:only|just) (?:analy[sz]e|explain|review|discuss|inspect|answer|read)\b")
_ASK = re.compile(
    r"^(?:请问|假如|假设|如果|能否|是否|怎么|如何|为什么|可否|只看|讨论|评估|解释|比如|例如)|"
    r"(?:可以|能|要不要).{0,36}(?:吗|呢)\??$|"
    r"^(?:(?:please|kindly) )?(?:if|suppose|imagine|example|for example|how|what|why|when|whether|"
    r"explain|discuss|evaluate|consider|review|assess|(?:can|could|should|may|would) (?:we|i))\b")
_ADD = re.compile(
    r"^(?:请(?:你)?|麻烦(?:你)?|帮我|给我|另外|此外|同时|顺便|还|再|也|并且?|然后|额外|现在|需要你?|要|继续|"
    r"我们|我|这次|这里|这个项目|补充一下|方便的话| ){0,7}"
    r"(?:新增|追加|增设|增加|加上|加个|加一个|加入|添加|补充(?:一个|一条|需求|要求)|补上|"
    r"还要|还需(?:要)?|也要|也需(?:要)?|同时要|再加|再支持|还得|也支持|还支持|新需求|新要求|"
    r"必须支持|需额外|额外支持|支持)|"
    r"^.{0,32}(?:并且?|顺便|再|同时)(?:增加|添加|加入|加上|加一个|加个|新增|追加)|"
    r"^.{0,48}(?:还|也|另外|额外|同时)(?:必须|应当|须|要|需要|得|新增|增加|支持)|"
    r"^.{0,64}\b(?:must|shall|should|needs? to) (?:also|additionally)\b|"
    r"^(?:(?:can|could|would|will) you |please |kindly |also |additionally[,:]? |now |"
    r"(?:we|i) (?:also )?(?:need|want) (?:you to )?){0,5}"
    r"(?:add|include|introduce|support|append|new requirements?|one more requirement|"
    r"also (?:provide|support|implement|deliver)|(?:we|i) also need)\b|"
    r"^(?:the )?(?:system|app|product|project|deliverable) (?:must|shall|also needs to) (?:also )?\w+")
_REVISE = re.compile(
    r"^(?:.{0,36}"
    r"(?:改成|改为|换成|调整为|上调至|下调至|缩短到|延长到|不再要求)|"
    r"(?:请)?(?:取消|删除|移除|去掉|撤销)\s*r\d+\b)|"
    r"^(?:(?:can|could|would|will) you |please |kindly |now ){0,4}"
    r"(?:(?:change|switch|replace|raise|lower|increase|reduce|set|adjust)\b.{1,60}\b(?:to|with)\b|"
    r"(?:remove|drop|delete|skip|cancel)\s+r\d+\b)")
_DETAIL = re.compile(
    r"错别字|标点|注释|测试用例|单元测试|修改.{0,15}(?:说明|文档|标题|措辞)|"
    r"\b(?:comments?|typos?|punctuation|examples?|unit tests?|test cases?|wording|formatting|"
    r"(?:documentation|docs?|tests?) (?:for|about|of))\b")


def _sentences(prompt):
    # Keep numbers such as 1,000 and 2.5 intact. Ignore fenced examples.
    text = re.sub(r"\x60\x60\x60.*?(?:\x60\x60\x60|$)", " ", normalized(prompt), flags=re.S)
    for line in re.split(r"[;。\n!]+|(?<=\?)\s*|(?<=\.)\s+", text):
        line = re.sub(r"^(?:[-*]\s+|\d+[.)、]\s*)", "", line.strip()).strip(" .")
        if line:
            yield line


def _restrictions(text):
    request = re.sub(r"\bread[ -]?only (?:field|column|property|attribute|endpoint|api|mode|flag)s?\b", "", text)
    result = {"edit"} if _READ.search(request) else set()
    for part in re.split(r"[,;。!\n]|\b(?:but|then|instead)\b|然后|但是", text):
        marker = _NO.search(part)
        if not marker or _ASK.search(part.strip()):
            continue
        target = part[marker.end():]
        for key, pattern in _FAMILIES.items():
            if re.search(pattern, target):
                result.add(key)
    return sorted(result)


def _kind(sentence):
    if _ASK.search(sentence) or _READ.search(sentence):
        return None
    if sentence.endswith(("吗", "呢", "?")) and not re.match(
            r"^(?:(?:can|could|will|would) you |请|帮我|麻烦)", sentence):
        return None
    for clause in re.split(r"(?<!\d),|,(?!\d)|\bbut\b|\band (?=(?:also )?(?:add|include)\b)|但是", sentence):
        part = clause.strip()
        if not part or _ASK.search(part) or _DETAIL.search(part) or _NO.match(part.lstrip("请")):
            continue
        if re.search(r"不要|禁止|不必|不需|无需|(?<![分区类识级特])别|没有|不要求|并非|不应|\b(?:not|never|avoid|without)\b",
                     part) and not re.match(r"^(?:(?:请)?(?:新增|追加|新)(?:需求|要求|约束)|new requirement)", part):
            continue
        if _ADD.search(part):
            return "addition"
        if _REVISE.search(part) or outline.change_request(part):
            return "revision"
    return None


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read(name):
    path = checked(item(name) / "mainline_state.json")
    if not path.exists():
        return dict(task=name, changes=[], focus=None)
    state = read_json(path)
    checksum = state.pop("checksum", None)
    require(state.get("task") == name and checksum == fingerprint(state),
            "主线记录与校验值不符，请恢复该任务记录。")
    return state


@contextmanager
def _edit(name):
    """Serialize the short read-modify-write of the authoritative task record."""
    folder = item(name)
    lock = checked(folder / "mainline.lock")
    for _ in range(40):
        try:
            with lock.open("x"):
                pass
            break
        except FileExistsError:
            time.sleep(.025)
    else:
        raise ValueError("任务主线正在更新，请稍后再试。")
    try:
        state = _read(name)
        before = fingerprint(state)
        yield state
        after = fingerprint(state)
        if before != after:
            write_json(folder / "mainline_state.json", dict(state, checksum=after))
    finally:
        lock.unlink()


def observe(name, prompt, readonly=False):
    """Return coarse flags. Persist only change type, fingerprint and task-local IDs."""
    prompt = prompt or ""
    restrictions = _restrictions(normalized(prompt))
    readonly = bool(readonly or "edit" in restrictions)
    flags = dict(readonly=readonly, restrictions=restrictions, change=None, pending_id=None, changes=[])
    if readonly:
        return flags
    flags["changes"] = [dict(kind=kind, fingerprint=fingerprint(sentence))
                        for sentence in _sentences(prompt) for kind in [_kind(sentence)] if kind]
    if flags["changes"]:
        flags["change"] = flags["changes"][0]["kind"]
    return bind(name, flags) if name else flags


def bind(name, flags):
    """Carry only this turn's unbound change fingerprints into an explicit attach."""
    if not flags.get("changes") or flags.get("readonly") or flags.get("pending_id"):
        return flags
    result = dict(flags)
    with _edit(name) as state:
        changes = state["changes"]
        pending = {c["fingerprint"]: c for c in changes if c["status"] == "pending"}
        for request in flags["changes"]:
            kind, stamp = request["kind"], request["fingerprint"]
            require(kind in ("addition", "revision") and re.fullmatch("[0-9a-f]{64}", stamp),
                    "无效变更标识")
            if stamp not in pending:
                record = dict(id="CH-%04d" % (len(changes)+1), kind=kind, fingerprint=stamp,
                              status="pending", created_at=_now())
                changes.append(record)
                pending[stamp] = record
            if not result.get("pending_id"):
                result["pending_id"] = pending[stamp]["id"]
    return result


def _incorporation(name, revision, change):
    require(nonempty(revision) and revision.casefold() != name.casefold(),
            "请用 --revision 指定已采用该变更的新任务版本。")
    spec, stamp = frozen(revision)
    d, _ = direction._load(revision, stamp["spec"])
    adopted = any(x["kind"] == "accepted" and x["change"]["type"] == "revision" for x in d["log"])
    require(d["origin"]["previous"] == name and adopted and not d["abandoned"],
            "需已采纳的直接后继版本，候选、撤回或其他任务不可替代。")
    for unit in checked_index(revision)["units"]:
        ids = spec.get("coverage", {}).get(unit["id"], {}).get("ids", [])
        if ids and any(fingerprint(line) == change["fingerprint"] for line in _sentences(unit["text"])):
            return dict(revision=revision, spec=stamp["spec"], source=unit["id"], requirements=ids)
    raise ValueError("新版本缺少对应变更的原文或验收项，请核对原文和覆盖表。")


def resolve(name, change_id, disposition, evidence, revision=None):
    require(disposition in ("incorporated", "withdrawn", "clarified"), "未知变更处置")
    require(nonempty(evidence) and len(evidence) <= 1500 and
            normalized(evidence.strip()) not in ("ok", "done", "todo", "n/a", "yes", "通过", "已处理"),
            "请记录可核对的用户决定或新版本依据。")
    require(disposition == "incorporated" or revision is None, "只有纳入新版本时可指定 --revision")
    with _edit(name) as state:
        change = next((c for c in state["changes"] if c["id"] == change_id), None)
        require(change and change["status"] == "pending", "变更不存在或已处理。")
        if disposition == "incorporated":
            change.update(_incorporation(name, revision, change))
        change.update(status=disposition, evidence=evidence.strip(), resolved_at=_now())
    refresh(name)
    return change


def _load(folder, filename):
    path = checked(folder / filename)
    return read_json(path) if path.exists() else {}


def _inherited(name, d):
    """A second version bump must not silently lose an unresolved earlier request."""
    seen = {name.casefold()}
    previous = d.get("origin", {}).get("previous")
    while previous:
        require(previous.casefold() not in seen, "任务版本关联成环，请核对变更历史。")
        seen.add(previous.casefold())
        for change in _read(previous)["changes"]:
            if change["status"] == "pending":
                yield dict(task=previous, id=change["id"], kind=change["kind"],
                           fingerprint=change["fingerprint"])
        if not direction._path(previous).is_file():
            break
        previous = direction._read(previous)[0]["origin"]["previous"]


def _selection(name, state, d):
    log = d.get("log", [])
    redirect = next((x for x in reversed(log) if x["kind"] == "redirect"), None)
    focus = state["focus"]
    if focus and (focus["version"] != d.get("version") or
                  (redirect and focus["direction_n"] < redirect["n"])):
        focus = None
    changes = state["changes"]
    pending = [{k: c[k] for k in ("id", "kind", "fingerprint")} for c in changes if c["status"] == "pending"]
    successor = next((c["revision"] for c in reversed(changes) if c["status"] == "incorporated"), None)
    selected = dict(task=name, focus=focus, pending=pending, superseded_by=successor,
                    previous_pending=list(_inherited(name, d)))
    if redirect:
        selected["redirect"] = {k: redirect[k] for k in ("n", "reason", "next")}
    return selected


def packet(name):
    """Stable, language-neutral review input, never write state during a packet read."""
    d = direction._read(name)[0] if direction._path(name).exists() else {}
    return _selection(name, _read(name), d)


def _phase(d, selected, report):
    if selected["superseded_by"]:
        return "superseded"
    if d.get("abandoned"):
        return "withdrawn"
    if report.get("draft"):
        return "registration"
    if report.get("error"):
        return "unverified"
    if selected["pending"] or selected["previous_pending"] or d.get("proposal"):
        return "change_review"
    if d.get("branch"):
        return "paused" if d["branch"]["status"] == "paused" else "exploration"
    if d.get("recheck"):
        return "recheck"
    if d.get("pending_redirect"):
        return "redirect_review"
    if report.get("passed"):
        return "verified"
    if any(r.get("file") and r.get("status") == "fail" for r in report["results"]):
        return "implementation"
    return "review"


def _recent(d, focus, rows):
    """Return concrete, bounded observations and current passing file references."""
    log = d.get("log", [])
    branch = d.get("branch")
    if not branch:
        branch = next((x.get("branch") for x in reversed(log) if x["kind"] == "redirect"), None)
    evidence = []
    if focus and focus.get("evidence"):
        evidence.append(dict(kind="focus", text=focus["evidence"][:360]))
    for step in reversed((branch or {}).get("steps", [])):
        if step.get("progress") and step.get("evidence"):
            evidence.append(dict(kind=step["result"], text=step["evidence"][:360]))
            break
    for x in reversed(log):
        if x["kind"] == "rechecked":
            evidence.append(dict(kind="recheck", requirements=x["ids"][:12], text=x["evidence"][:360]))
            break
    for row in rows:
        if row.get("file") and row["status"] == "pass" and row.get("sha256"):
            evidence.append(dict(kind="verification", requirement=row["id"], file=row["file"],
                                 sha256=row["sha256"]))
            if len(evidence) >= 6:
                break
    return evidence


def current_note(name, d):
    """A redirect supersedes the previous note even when both events share a second."""
    progress = _load(item(name), "progress.json")
    redirect = next((x for x in reversed(d.get("log", [])) if x["kind"] == "redirect"), None)
    if redirect:
        newer = (progress["direction_n"] >= redirect["n"] if "direction_n" in progress else
                 progress.get("time", "") > redirect["time"])
        if not newer:
            return ""
    return str(progress.get("note", ""))


def _summary(name, report, state):
    folder = item(name)
    spec = _load(folder, "spec.json") if not report.get("draft") else {}
    d = direction._read(name)[0] if direction._path(name).exists() else {}
    plan = d.get("plan", {})
    data = _selection(name, state, d)
    focus, redirect = data["focus"], data.get("redirect")
    progress = current_note(name, d)
    rows = report.get("results", [])
    active = d.get("branch")
    requirements = [r["id"] for r in spec.get("requirements", [])]
    known = set(requirements)
    open_ids = [r["id"] for r in rows if r["id"] in known and r["status"] != "pass"]
    tests = report.get("workspace", {}).get("tests", [])
    pending = [t["id"] for t in tests if t["status"] != "pass"]
    unverified = {t["requirement"] for t in tests if t["status"] != "pass"}
    open_ids.extend(r for r in requirements if r in unverified and r not in open_ids)
    associated = open_ids or requirements
    if d.get("recheck"):
        associated = d["recheck"]["ids"]
    elif active:
        associated = plan["modules"][active["module"]]["requirements"]
    elif focus:
        associated = focus["requirements"]
    budget = {}
    if "cost_budget" in plan:
        admitted = _load(folder, "sentinel.json").get("admitted", 0)
        budget.update(limit=plan["cost_budget"], admitted=admitted,
                      remaining=max(0, plan["cost_budget"] - admitted))
    if active:
        budget["branch"] = {k: active[k] for k in ("spent", "budget", "depth", "max_depth")}
    phase = _phase(d, data, report)
    next_step = ""
    if phase == "verified":
        next_step = i18n.tr("已通过当前登记项，按最新指示交付", "Checks passed. Follow the latest delivery instructions.")
    elif phase == "superseded":
        next_step = i18n.tr("核对后继任务 ", "Check successor ") + data["superseded_by"]
    elif phase == "withdrawn":
        next_step = i18n.tr("返回前一版本核对", "Review the previous version")
    elif phase == "change_review":
        next_step = i18n.tr("核对待办变更、原件与影响范围", "Check the requested changes, originals and impact")
    elif phase == "recheck":
        next_step = i18n.tr("复验受影响的需求", "Recheck affected requirements")
    elif active:
        next_step = (active["advice"] if active["status"] == "paused" else active["experiment"])
    elif focus:
        next_step = focus["next"]
    elif redirect and not progress:
        next_step = redirect["next"]
    elif pending:
        next_step = i18n.tr("核对并重跑必过测试 ", "Verify and rerun required test ") + pending[0]
    elif progress:
        next_step = progress[:320]
    elif open_ids:
        next_step = i18n.tr("核对需求 ", "Verify requirement ") + open_ids[0]
    if phase in ("implementation", "review") and focus and focus.get("phase"):
        phase = focus["phase"]
    data.update(goal=plan.get("goal", spec.get("goal", "")),
                phase=phase, requirements=associated, open=open_ids, pending_tests=pending,
                next=next_step, progress=progress[:320],
                evidence=_recent(d, focus, [r for r in rows if r["id"] not in unverified]),
                abandoned=redirect["reason"] if redirect else "",
                budget=budget, version=d.get("version"), previous=d.get("origin", {}).get("previous"),
                spec=report.get("baseline", {}).get("spec"))
    return data


def refresh(name, report=None):
    """Rebuild the machine-readable checkpoint. The cache never authorizes a change."""
    if report is None:
        from flow import inspect
        report = inspect(name, save=False)
        if "mainline" in report:
            return report["mainline"]
        require("error" not in report, report.get("error"))
    data = _summary(name, report, _read(name))
    path = checked(item(name) / "mainline.json")
    try:
        unchanged = path.is_file() and read_json(path) == data
    except ValueError:
        unchanged = False
    if not unchanged:
        write_json(path, data)
    return data


def apply_gate(name, report):
    data = refresh(name, report)
    report["mainline"] = data
    if data["pending"]:
        ids = ", ".join(c["id"] for c in data["pending"][:8])
        report["results"].append(dict(id="@CHANGE", status="fail",
                                      reason=i18n.tr("未处置的需求变更 ", "Unresolved changes ") + ids))
        report["passed"] = False
    if data["previous_pending"]:
        ids = ", ".join(c["task"] + "/" + c["id"] for c in data["previous_pending"][:8])
        report["results"].append(dict(id="@PREVIOUS_CHANGE", status="fail",
                                      reason=i18n.tr("旧版变更尚未处置 ", "Earlier changes still pending ") + ids))
        report["passed"] = False
    if data["superseded_by"]:
        report["results"].append(dict(id="@SUPERSEDED", status="fail",
                                      reason=i18n.tr("已由新版本替代 ", "Superseded by ") + data["superseded_by"]))
        report["passed"] = False


def context(name, report=None):
    """Only present current instructions. In particular never re-inject an obsolete note."""
    data = (report or {}).get("mainline") or refresh(name, report)
    fields = {
        "phase": data["phase"], "version": data["version"], "pending_tests": data["pending_tests"][:8],
        "requirements": data["requirements"][:10], "progress": data["progress"],
        "next": data["next"][:320], "abandoned": data["abandoned"][:220], "budget": data["budget"],
        "pending": [c["id"] for c in data["pending"][:8]], "superseded_by": data["superseded_by"],
        "previous_pending": [c["task"] + "/" + c["id"] for c in data["previous_pending"][:8]],
    }
    if data["evidence"]:
        first = data["evidence"][0]
        fields["evidence"] = first.get("text", first.get("file", ""))[:220]
    if data["focus"]:
        fields["focus"] = data["focus"]["requirements"][:10]
    if fields["progress"] and fields["progress"] == fields["next"]:
        del fields["next"]
    zh = dict(phase="阶段", version="版本", pending_tests="未过测试", requirements="关联需求", progress="进度", next="下一步",
              abandoned="转向原因", budget="预算", pending="待处理变更", superseded_by="后继版本",
              previous_pending="旧版待处理变更", evidence="近期依据", focus="当前重点")
    return {(k if i18n.en() else zh[k]): v for k, v in fields.items() if v}


def add_cli(sub):
    main = sub.add_parser("mainline", help="恢复主线或指定下一阶段")
    actions = main.add_subparsers(dest="operation")
    actions.add_parser("status")
    focus = actions.add_parser("focus")
    focus.add_argument("--requirement", dest="requirements", required=True, action="append")
    focus.add_argument("--next", required=True)
    focus.add_argument("--phase")
    focus.add_argument("--evidence")
    changes = sub.add_parser("change", help="核对待办变更")
    actions = changes.add_subparsers(dest="operation")
    actions.add_parser("list")
    action = actions.add_parser("resolve")
    action.add_argument("id")
    action.add_argument("disposition", choices=["incorporated", "withdrawn", "clarified"])
    action.add_argument("--revision")
    action.add_argument("--evidence", required=True)


def command(name, args):
    require(name, i18n.tr("先关联任务。", "Attach a task first."))
    if args.action == "change":
        if args.operation == "resolve":
            return resolve(name, args.id, args.disposition, args.evidence, args.revision)
        return dict(task=name, changes=_read(name)["changes"])
    if args.operation == "focus":
        spec, stamp = frozen(name)
        require(set(args.requirements) <= {r["id"] for r in spec["requirements"]}, "未知验收需求")
        direction._check_text(args.next, *(x for x in (args.phase, args.evidence) if x is not None))
        d = direction._load(name, stamp["spec"])[0] if direction._path(name).exists() else {}
        require(not d.get("abandoned"), "候选版本已撤回。")
        with _edit(name) as state:
            require(not any(x["status"] == "incorporated" for x in state["changes"]), "该任务已被替代。")
            state["focus"] = dict(requirements=list(dict.fromkeys(args.requirements)),
                                  phase=args.phase, next=args.next, evidence=args.evidence,
                                  version=d.get("version"), direction_n=len(d.get("log", [])))
    return refresh(name)
