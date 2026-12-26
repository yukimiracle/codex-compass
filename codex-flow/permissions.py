"""Source-backed high-cost permissions. Never infer approval from goal text alone."""
from pathlib import Path
import re

import scope
import verify
from verify import nonempty, require


ALLOW = dict(
    train=r"训练模型|模型训练|训练.{0,8}(?:模型|网络)|微调|"
          r"\b(?:(?:re|pre)?train(?:ing)?|fine[ -]?tun(?:e|ing))\b"
          r"(?![ -](?:schedules?|timetables?|times?|stations?|tickets?|sets?|data\w*|materials?)\b)",
    dataset=r"(?:构建|制作|准备|生成|收集)(?:训练集|训练数据|数据集)|"
            r"\b(?:prepare|build|create|generate|collect|preprocess)\b.{0,36}"
            r"\b(?:data[ -]?sets?|training (?:data|sets?))\b",
    deploy=r"部署|上线|\b(?:re)?deploy(?:ment|ing)?\b|\brelease to production\b",
    bulk=r"批量(?:生成|推理|渲染)|\b(?:batch|bulk)[ -](?:image )?(?:generat(?:e|ion)|render(?:ing)?|inference)\b|"
         r"\b(?:generate|render)\b.{0,40}\b(?:in (?:batches|bulk)|batches? of)\b")
# Prohibitions can name a family without an action verb. Such a mention
# alone must never authorize the corresponding command.
EXCLUDE = dict(train=r"训练|\b(?:(?:re|pre)?trained|fine[ -]?tuned)\b",
               dataset=r"训练集|数据集|训练数据|\b(?:data[ -]?sets?|training (?:data|sets?))\b",
               deploy=r"\b(?:(?:re)?deploy(?:ments?|ed)|released to production)\b",
               bulk=r"批量|\b(?:batch(?:es)?|bulk)\b")
NEG = re.compile(
    r"不|仅|禁止|不得|避免|拒绝|无须|无需|排除|模拟|示例|防止|检查|阻止|"
    r"\b(?:without|avoid|never|no|not|cannot|\w+n['’]t|forbid(?:den)?|prohibit(?:ed)?|"
    r"prevent|ban(?:ned)?|disallow(?:ed)?|exclude[ds]?|unauthori[sz]ed|skip(?:ped)?|"
    r"disable[ds]?|out of scope|off[ -]limits)\b", re.I)
REFERENCE = re.compile(
    r"[?？]|文档|说明|教程|计划|讨论|只读|脚本|命令|"
    r"^\s*(?:test|study|evaluate|inspect|describe|compare|analy[sz]e)\b|"
    r"\b(?:docs?|documentation|document|examples?|guides?|tutorials?|reports?|logs?|"
    r"scripts?|commands?|plans?|planning|read|explain|discuss|review|simulate|mock|dry[ -]?run)\b", re.I)


def _action(match):
    """Filter individual references so an explicit second action still counts."""
    before = match.string[:match.start()]
    after = match.string[match.end():]
    if re.search(r"\bfor\s+(?:model\s+)?$", before, re.I):
        return False
    if re.search(r"\b(?:data[ -]?sets?|data|tools?|pipelines?|scripts?)\s+to\s+$", before, re.I):
        return False
    if re.match(r"[ -](?:config(?:uration)?s?|pipelines?|tools?|workflows?|utilities|utility|code)\b",
                after, re.I):
        return bool(re.search(r"\b(?:run|execute|start|launch)\s+(?:(?:a|the|our|model)\s+)*$", before, re.I))
    return True


def _families(text, boundary=False):
    """Separate goal scope from exclusions. A negative always wins for its family."""
    allowed, excluded = set(), set()
    # Python treats both Han characters and Latin letters as word characters.
    # Keep mixed prohibitions like 禁止training visible to English word boundaries.
    text = re.sub(r"(?<=[\u3400-\u9fff])(?=[a-z])|(?<=[a-z])(?=[\u3400-\u9fff])", " ", text, flags=re.I)
    for clause in re.split(r"[。；;\n]|(?<=[.!?])\s+|"
                           r"(?:[,，]\s*|\s+but\s+)(?=禁止|不得|不要|避免|(?:but )?(?:do not|don't|no|never|avoid)\b)|"
                           r"\s+(?=without (?:deployment|training|fine[ -]?tuning|batch generation)\b)",
                           text, flags=re.I):
        negative = boundary or NEG.search(clause)
        if not negative and REFERENCE.search(clause):
            continue
        if not negative:
            # Editing train.py does not request training.
            clause = re.sub(r"(?<!\S)\S+\.(?:py|sh|ps1|cmd|bat|exe|js|ts|rb)\b", "", clause, flags=re.I)
        for family, pattern in ALLOW.items():
            if negative:
                if re.search(pattern, clause, re.I) or re.search(EXCLUDE[family], clause, re.I):
                    excluded.add(family)
            elif any(_action(m) for m in re.finditer(pattern, clause, re.I)):
                allowed.add(family)
    return allowed - excluded, excluded


def entry_path(event, entry=None):
    """Normalize a simple invocation exactly as the module attribution code does."""
    data = event.get("tool_input")
    if not isinstance(data, dict) or not ("command" in data or "cmd" in data):
        return None
    try:
        targets = [entry] if entry else scope._targets(event, data)
        if len(targets) != 1 or not targets[0]:
            return None
        base = scope._project_path(event.get("cwd", str(verify.ROOT)), verify.ROOT)
        bases = {scope._project_path(data[k], base) for k in ("cwd", "workdir") if k in data}
        if len(bases) > 1:
            return None
        path = scope._project_path(targets[0], bases.pop() if bases else base)
        return path.relative_to(verify.ROOT)
    except (OSError, RuntimeError, ValueError):
        return None


# Proposals, examples, and reported past activity are not affirmative instructions.
_UNCERTAIN = re.compile(
    r"是否|考虑|可能|假如|如果|曾经|可选|评估|修复|编写|设计|实现|支持|讨论|培训|方案|"
    r"\b(?:if|might|maybe|could|would|consider|optional|previously|yesterday|"
    r"support|implement|fix|design|evaluat\w*|discuss\w*|describ\w*|example\w*)\b", re.I)


def _evidence(matrix, plan):
    """Relate a positive instruction to the module owning the mapped requirement."""
    evidence, excluded = set(), set()
    for row in matrix:
        text = row["text"]
        positive, negative = _families(text)
        excluded.update(negative)
        if not positive or not row["requirements"] or _UNCERTAIN.search(text):
            continue
        # Existing workflow semantics allow data preparation for approved training.
        if "train" in positive:
            positive.add("dataset")
        for mid, module in plan["modules"].items():
            if set(row["requirements"]).intersection(module["requirements"]):
                evidence.update((family, row["unit"], mid) for family in positive)
    if "train" in excluded:
        excluded.add("dataset")
    return evidence, excluded


def validate_permissions(name, spec, plan, matrix=None):
    """Check the optional allowlist at creation, plan acceptance and before use."""
    if "permissions" not in spec:
        return
    grants = spec["permissions"]
    require(isinstance(grants, list), "permissions 须为数组")
    if not grants:
        return
    if matrix is None:
        from traceability import checked_index
        matrix = [dict(unit=u["id"], text=u["text"],
                       requirements=spec["coverage"][u["id"]]["ids"])
                  for u in checked_index(name)["units"]]
    evidence, excluded = _evidence(matrix, plan)
    seen = set()
    for grant in grants:
        require(isinstance(grant, dict) and set(grant) == {"family", "module", "source", "entry"}
                and all(map(nonempty, grant.values())), "permissions 项需填写 family、module、source、entry")
        family, mid = grant["family"], grant["module"]
        source, path = grant["source"], grant["entry"]
        require(family in ALLOW and mid in plan["modules"], "permissions 存在未知动作或模块")
        require((family, source, mid) in evidence and family not in excluded,
                "permissions 缺少该模块对应的明确原文授权或与原文冲突")
        if path != "*":
            entry = verify.project_file(path)
            require(not re.search(r'[\x00-\x1f*?"<>|$\x60]', path)
                    and (not entry.exists() or entry.is_file()), "permissions.entry 须为项目入口文件或 *")
            owner, _ = scope.locate(dict(tool_name="Write", tool_input={"path": path}), plan, spec)
            require(owner == mid, "permissions.entry 与模块归属不一致")
        key = (family if path == '*' else None, mid, Path(path))
        require(key not in seen, "permissions 存在重复授权")
        seen.add(key)


def restriction(family, module, event, spec, plan, matrix):
    """Only call with a verified matrix and a validated optional permission list."""
    evidence, excluded = _evidence(matrix, plan)
    if family in excluded:
        return "boundary"
    if "permissions" in spec:
        path = entry_path(event)
        for grant in spec["permissions"]:
            if (grant["family"] == family and grant["module"] == module
                    and (grant["entry"] == "*" or Path(grant["entry"]) == path)):
                return None
    elif any(f == family and m == module for f, _, m in evidence):
        return None
    return "permission"
