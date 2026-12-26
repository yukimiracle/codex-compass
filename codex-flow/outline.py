"""Pure 3B outline checks. Text signals call for review and never imply approval."""
from collections import defaultdict
from decimal import Decimal
import re

from constraint_check import _claims, _without_bounds
from routing import english_request, normalized
from verify import identifier, nonempty, require


def seed(spec):
    """Draft an editable outline without interpreting additional exclusions."""
    return dict(goal=spec["goal"], constraints=list(spec.get("constraints", [])), boundaries=[],
                modules={"Main": dict(title="主要交付", depends=[],
                                      requirements=[r["id"] for r in spec["requirements"]])})


def _strings(items, label):
    require(isinstance(items, list) and all(map(nonempty, items)), label + " 须为非空字符串组成的列表")


def _edges(modules):
    followers = defaultdict(set)
    for key, module in modules.items():
        for dep in module["depends"]:
            followers[dep].add(key)
    return followers


def _inspect(plan, spec):
    """Return coverage gaps separately so a deletion preview can explain them."""
    require(isinstance(plan, dict) and
            set(plan) - {"cost_budget"} == {"goal", "constraints", "boundaries", "modules"},
            "大纲字段须为 goal、constraints、boundaries、modules，可选 cost_budget")
    if "cost_budget" in plan:
        require(type(plan["cost_budget"]) is int and plan["cost_budget"] >= 0,
                "项目高成本放行次数 cost_budget 须为非负整数")
    require(nonempty(plan["goal"]), "总体目标不能为空")
    for name in ("constraints", "boundaries"):
        _strings(plan[name], name)
    modules = plan["modules"]
    require(isinstance(modules, dict), "modules 须为对象")
    ids = {r["id"] for r in spec["requirements"]}
    covered, counts, dangling = set(), {}, set()
    for key, module in modules.items():
        identifier(key)
        require(isinstance(module, dict) and set(module) - {"routes"} == {"title", "depends", "requirements"},
                key + " 模块字段须为 title、depends、requirements，可选 routes")
        require(nonempty(module["title"]), key + " 模块名称不能为空")
        for name in ("depends", "requirements"):
            items = module[name]
            _strings(items, key + " " + name)
            require(len(items) == len(set(items)), key + " 的 " + name + " 编号重复")
            for item in items:
                identifier(item)
        require(module["requirements"], key + " 至少关联一条验收需求")
        covered.update(module["requirements"])
        absent = set(module["depends"]) - modules.keys()
        dangling.update(absent)
        counts[key] = len(module["depends"]) - len(absent)
    require(not covered - ids, "出现未登记的需求 " + ", ".join(sorted(covered - ids)))
    if any("routes" in m for m in modules.values()):
        from scope import validate_routes
        validate_routes(plan, spec)

    # Kahn's algorithm also handles dependency chains beyond Python's recursion limit.
    followers = _edges(modules)
    ready = [k for k in counts if not counts[k]]
    while ready:
        for child in followers[ready.pop()]:
            counts[child] -= 1
            if not counts[child]:
                ready.append(child)
    require(not any(counts.values()), "模块存在循环依赖")
    return sorted(ids - covered), sorted(dangling)


def validate(plan, spec):
    missing, dangling = _inspect(plan, spec)
    require(plan["modules"], "大纲至少需要一个模块")
    require(not missing, "大纲未覆盖需求 " + ", ".join(missing))
    require(not dangling, "依赖不存在的模块 " + ", ".join(dangling))


def _delta(before, after):
    return (sorted(after.keys() - before.keys()), sorted(before.keys() - after.keys()),
            sorted(k for k in before.keys() & after.keys() if before[k] != after[k]))


def _module_map(plan):
    return {k: (m["title"], set(m["depends"]), set(m["requirements"]),
                {rid: set(paths) for rid, paths in m.get("routes", {}).items()})
            for k, m in plan["modules"].items()}


def _downstream(roots, old, new):
    # An edge can disappear in the new revision. Its earlier consumers still matter.
    followers = _edges(old)
    for key, children in _edges(new).items():
        followers[key].update(children)
    seen, pending = set(roots), list(roots)
    while pending:
        for key in followers[pending.pop()]:
            if key not in seen:
                pending.append(key)
                seen.add(key)
    return seen


def impact(old, new, spec, new_spec=None):
    """Compare complete revisions. The caller must validate before accepting a preview."""
    if new_spec is None:
        new_spec = spec
    validate(old, spec)
    missing, dangling = _inspect(new, new_spec)
    prior, current = old["modules"], new["modules"]
    before, after = ({r["id"]: r for r in s["requirements"]} for s in (spec, new_spec))
    added, removed, modified = _delta(_module_map(old), _module_map(new))
    created, deleted, edited = _delta(before, after)
    conflicts = []
    if old["goal"] != new["goal"] or spec["goal"] != new_spec["goal"]:
        conflicts.append("总体目标变化，须与原始目标核对")
    if (sorted(old["constraints"]) != sorted(new["constraints"]) or
            sorted(spec.get("constraints", [])) != sorted(new_spec.get("constraints", []))):
        conflicts.append("核心约束变化，须逐项核对保留和取舍")
    if sorted(old["boundaries"]) != sorted(new["boundaries"]):
        conflicts.append("项目边界变化，须核对新增或移出的范围")
    if old.get("cost_budget") != new.get("cost_budget"):
        conflicts.append("项目高成本放行预算变化，须核对额度并确认")
    global_change = bool(conflicts)
    for rows, reason in ((deleted, "删除原有需求"), (edited, "修改原有验收需求"),
                         (missing, "大纲未覆盖需求"), (dangling, "依赖不存在的模块")):
        if rows:
            conflicts.append(reason + " " + ", ".join(rows))

    # Check changed content against the *prior* policy, even if edited at the same time.
    for key in added + modified:
        title = current[key]["title"]
        if key in prior and prior[key]["title"] == title:
            continue
        conflicts.extend("模块 " + key + " " + msg for msg in detect(old, title, spec))
    for rid in created + edited:
        conflicts.extend("需求 " + rid + " " + msg for msg in detect(old, after[rid]["criterion"], spec))

    changed_ids = set(created + deleted + edited + missing)
    roots = set(added + removed + modified)
    for modules in (prior, current):
        for key, module in modules.items():
            if global_change or changed_ids.intersection(module["requirements"]):
                roots.add(key)
    affected = _downstream(roots, prior, current)
    affected_ids = changed_ids.copy()
    for modules in (prior, current):
        for key in affected.intersection(modules):
            affected_ids.update(modules[key]["requirements"])
    return dict(changed=bool(affected or changed_ids or conflicts), conflicts=conflicts,
                added_modules=added, removed_modules=removed, modified_modules=modified,
                added_requirements=created, removed_requirements=deleted, modified_requirements=edited,
                missing_requirements=missing, missing_dependencies=dangling,
                affected_modules=sorted(affected), affected_requirements=sorted(affected_ids))


# These are review signals. Match a named action with its local polarity, without
# carrying a question or a negation into the next independent instruction.
_QUESTION = re.compile(
    r"^(?:请你?|先|只|仅|帮我)*(?:解释|讨论|说明|分析|评估|比较|查看|询问|请问|只读)|"
    r"^(?:(?:can|could|would|will) you )?(?:(?:please|only|just|kindly) ){0,3}"
    r"(?:why|how|what|whether|when|where|(?:can|could|should|would|may) (?:we|i)|"
    r"explain|tell me|show me|discuss|review|read|inspect|evaluate|analy[sz]e|compare|assess)\b|"
    r"是否|能否|为什么|如何|会不会|可不可以|能不能|[吗呢?]$")
_NO = re.compile(
    r"禁止|严禁|不得|不可(?!用性)|不能|不允许|不准|不应|不要|无需|不用|不再|切勿|请勿|勿|"
    r"(?:^|(?<=[再也先请就]))别(?!名)|(?:^|(?<=[先暂绝]))不(?!同|足|错|断|仅|少于|超过)|"
    r"避免|拒绝|防止|不(?=联网|上传|使用|采用|提供|支持|启用|修改|删除|改变|执行|取消|移除|新增)|"
    r"\b(?:no|never|not(?! only\b)|avoid|forbid|prohibit|disallow|without|prevent|refrain from|"
    r"ban(?: on)?|prohibition on|restriction on|(?:prohibited|forbidden|banned) from)\b")
_DROP = re.compile(
    r"取消|删除|删掉|移除|撤销|停止|放弃|去掉|舍弃|省略|忽略|绕过|跳过|弱化|降低|放宽|废除|禁用|关闭|"
    r"不必|可选|不做|不需要|不要求|改为建议|"
    r"\b(?:drop|remove|delete|disable|skip|abandon|ignore|bypass|stop|relax|weaken|optional|"
    r"cancel|omit|discard|waive|lift|eliminate|deprioritize)\b")
_LEAD = re.compile(
    r"^(?:系统|平台|项目|服务|程序|必须|务必|须|应当|需要|要|应|始终|保留|确保|保持|支持|实现|提供|"
    r"完成|交付|生成|提交|使用|采用|进行|启用|允许|the |a |an |must |shall |keep |support |"
    r"retain |ensure |provide |deliver |enable |use |allow |to |maintain |preserve |include |"
    r"should |always |be able to |be permitted to |be allowed to |permitted to |allowed to )+")
_TAIL = re.compile(
    r"^(?:的|功能|能力|支持|要求|模块|机制|规则|限制|约束|检查|模式|步骤|了|吧|即可|"
    r"support|requirements?|modules?|mode|features?|rules?|checks?|now|please|entirely|completely|\s)*$")
_META = re.compile(
    r"^(?:原有|原始|原来|已有|当前|之前|最初|所有|全部|项目|总体|核心|关键|强制|原|的|"
    r"all |the |original |existing |core |overall |project |initial |current |mandatory )*"
    r"(?:目标|方向|边界|限制|约束|需求|验收(?:项|标准|条件)?|goals?|objectives?|constraints?|"
    r"requirements?|boundar(?:y|ies)|acceptance criteria|scope)$")

_PASSIVE_NO = re.compile(
    r"(?<!\S)(?:(?:is|are|was|were|has been|have been|must be|shall be) )?"
    r"(?:(?:prohibited|forbidden|banned)(?! from\b)|disallowed|out of scope|cancelled|canceled|disabled|"
    r"not (?:allowed|permitted|authorized|in scope)(?! to\b)|(?:must|shall|may|should|can|will) not be "
    r"(?:done|performed|allowed|enabled))\b")
_DESCRIPTION = re.compile(
    r"的?(?:说明|文档|示例|描述|名称|措辞|格式)|"
    r"(?:docs?|documentation|examples?|description|name|wording|format|comments?|guide|risks?)\b")


def _parts(text, action=False):
    value = normalized(text)
    for sentence in re.split(r"(?<=[?!。;\n])|(?<=\.)\s+", value):
        sentence = sentence.strip(" .;!。\r\n")
        if action and sentence.endswith(("?", "吗", "呢")):
            if not english_request(sentence):
                continue
            sentence = sentence.rstrip("?")
        for item in re.split(r"(?<!\d),|,(?!\d)|然后|但是|并且|并(?=保留)|\b(?:but|then|however)\b", sentence):
            part = " ".join(item.split())
            if part and not (action and _QUESTION.search(part)):
                # Keep English action and object together across articles and
                # common inflections, leaving identifiers and numbers intact.
                part = re.sub(r"\b(train(?:ing)?|upload|share|send|publish|collect|deploy|remove|keep|retain|use)"
                              r" (?:the|an?|any) (?=[a-z])", r"\1 ", part)
                yield re.sub(r"\b(?:train(?:ing)? (?:new )?models?|model training|training$)\b", "train models", part)


def _spans(text, target):
    """Literal phrases from the plan. Prevent partial English words (train/strain)."""
    if not target:
        return
    start = 0
    while True:
        pos = text.find(target, start)
        if pos < 0:
            return
        start = pos + len(target)
        if ((pos and target[0].isascii() and re.match("[a-z0-9_]", text[pos-1])) or
                (start < len(text) and target[-1].isascii() and re.match("[a-z0-9_]", text[start]))):
            continue
        yield text[:pos].rstrip(), text[start:].lstrip()


def _asserted(action, target):
    for left, right in _spans(action, target):
        if left.endswith("不") or _DESCRIPTION.match(right) or _PASSIVE_NO.match(right) or re.match(
                r"的?风险|注意事项|的?可行性|"
                r"的?(?:操作|动作|计划)?(?:已经|已|将)?(?:取消|停止|删除|撤销)", right):
            continue
        # Removing a prohibition reverses the prohibition.
        drop = _DROP.search(left)
        if drop and not _NO.search(left[:drop.start()]) and (
                _NO.search(left, drop.end()) or re.match("的?(禁令|限制|约束)", right)):
            return True
        if not (_NO.search(left) or _DROP.search(left) or _NO.match(right)):
            return True
    return False


_CHANGE = re.compile(
    r"(?:删除|取消|去掉|移除|砍掉|新增|降低|放宽|不再要求|替换|修改|更改|调整|变更|更新(?=验收|需求|目标|约束)).{0,25}?"
    r"(?:功能|模块|验收|要求|约束|目标|上限|下限|需求|边界)|"
    r"\b(?:add|drop|remove|replace|weaken|change|modify|alter|revise|update|delete|relax|reduce|"
    r"expand|narrow|redefine|switch|skip|abandon|discard|omit|waive|adjust|cancel|lower|raise)\b.{0,50}?"
    r"\b(?:requirements?|constraints?|modules?|goals?|objectives?|features?|boundar(?:y|ies)|scope|"
    r"acceptance criteria|deliverables?|limits?|thresholds?)\b")


def change_request(text):
    """A proposal may require impact analysis without violating an existing policy."""
    for action in _parts(text, action=True):
        for change in _CHANGE.finditer(action):
            if re.search(r"\b(?:docs?|documentation|descriptions?|examples?|tests?|comments?|typos?|bugs?) "
                         r"(?:for|of|in|about)\b", change[0]):
                continue
            if not _NO.search(action[:change.start()]) and not _DESCRIPTION.match(action[change.end():].lstrip()):
                return True
    return False


def _weakened(action, target):
    for left, right in _spans(action, target):
        if _TAIL.fullmatch(right):
            for marker in (_DROP.search(left), _NO.search(left)):
                if marker and not _NO.search(left[:marker.start()]):
                    gap = left[marker.end():].strip()
                    if not _DROP.search(gap) and not re.search(r"修改|改变|变更|调整|change|modify", gap):
                        return True
        suffix = re.sub(r"^(?:功能|要求|支持|改为|改成|设为|变为|可以|可(?!选)|is |are |becomes |now |"
                        r"can be |should be |will be |must be |shall be )+", "", right)
        if _NO.search(left):
            continue
        if re.match(r"(?:removed|dropped|disabled|deleted|skipped|waived|omitted|"
                    r"(?:not|no longer) (?:required|mandatory|necessary|needed|supported))\b", suffix):
            return True
        if re.match(r"not (?:removed|dropped|disabled|deleted|skipped|waived|omitted)\b", suffix):
            continue
        if _DROP.match(suffix) or (_NO.match(suffix) and not _DROP.search(suffix)):
            return True
    return False


def _targets(phrase):
    """Keep the explicit subject in 'X、Y须达标' as well as verb-first requirements."""
    for term in phrase.split("、"):
        # "The system must keep logs" and "Logs must be retained" express
        # the same required object. Do not treat "the system" as the target.
        modal = re.match(r"^(.{1,60}?) (?:must|shall|should|needs? to|is required to) (.+)$", term)
        if modal:
            term = modal[1] if modal[2].startswith("be ") else modal[2]
        term = _LEAD.sub("", term.strip()).strip()
        if term:
            yield term
        if term == "training":
            yield "train models"
        subject = re.match(r"^(.{2,24}?)(?:必须|应当|须|需要|要|应)(?!求).+", term)
        if subject:
            yield subject[1]


def _bounds(text):
    # Reuse the 2.5 parser for topic aliases, equivalent units and Chinese numerals.
    for claim in _claims(text):
        if claim.kind == "数值、单位或方向" and claim.topic:
            m = re.fullmatch(r"([≥≤<>=])(-?\d+(?:\.\d+)?)([^\d.].*)", claim.key)
            if m:
                yield claim.topic, m[3], m[1], Decimal(m[2])


def _looser(original, candidate):
    topic, unit, op, value = original
    other, scale, sign, number = candidate
    if topic != other or unit != scale:
        return False
    if op == "=":
        return sign != "=" or value != number
    upper = op in "≤<"
    if sign != "=" and upper != (sign in "≤<"):
        return True
    if value == number:
        return op in "<>" and sign != op
    return number > value if upper else number < value


def _rules(plan, spec):
    yield "总体目标", plan["goal"]
    if plan["goal"] != spec["goal"]:
        yield "冻结目标", spec["goal"]
    constraints = list(plan["constraints"])
    constraints.extend(c for c in spec.get("constraints", []) if c not in constraints)
    for i, text in enumerate(constraints, 1):
        yield "约束第%d条" % i, text
    for i, req in enumerate(spec["requirements"], 1):
        yield "验收需求第%d条" % i, req["criterion"]


def _network_conflict(rule, actions):
    if not re.search(r"(?:必须|仅限?|须|只)在?本地|本地(?:运行|处理|部署)|离线|"
                     r"\b(?:local[ -]only|offline|(?:run|work|operate) locally)\b", rule):
        return False
    for action in actions:
        if any(key in rule and _weakened(action, key) for key in ("离线", "offline")):
            return True
        if re.search(r"仅|只|强制|必须|依赖|改为|改成|改用|\b(?:only|requires?|must|switch to|"
                     r"depend on|rely on|move to|use)\b", action):
            if any(_asserted(action, key) for key in ("联网", "在线", "云端", "云服务",
                                                      "online", "cloud", "internet", "network access")):
                return True
    return False


def _policy(rule):
    """Handle both exclusion phrases and complete prohibition sentences."""
    passive = _PASSIVE_NO.search(rule)
    if passive and passive.start():
        return True, rule[:passive.start()].strip()
    negative = _NO.search(_without_bounds(rule))
    if negative:
        phrase = re.sub(r" (?:is|are) (?:allowed|permitted)$", "", rule[negative.end():].strip())
        return True, phrase
    return False, rule


def detect(plan, text, spec):
    """Only return fixed reason labels and rule positions, never user or task excerpts."""
    actions = list(_parts(text, action=True))
    if not actions:
        return []
    issues = []
    for a in actions:
        for marker in _DROP.finditer(a):
            if not _NO.search(a[:marker.start()]) and _META.fullmatch(a[marker.end():].strip()):
                issues.append("要求跳过或削弱项目目标、边界或验收条件")
    for i, boundary in enumerate(plan["boundaries"], 1):
        if any(_asserted(a, target) for part in _parts(boundary)
               for target in _targets(_policy(part)[1]) for a in actions):
            issues.append("触及项目边界第%d条" % i)
    numbers = [b for a in actions if not _NO.search(_without_bounds(a)) for b in _bounds(a)]
    for label, content in _rules(plan, spec):
        for rule in _parts(content):
            if numbers and any(_looser(b, other) for b in _bounds(rule) for other in numbers):
                issues.append(label + "的同项数值限制可能被削弱")
            negative, phrase = _policy(rule)
            targets = list(_targets(phrase))
            if negative:
                if any(_asserted(a, target) for target in targets for a in actions):
                    issues.append(label + "的禁止项可能被执行")
            elif any(_weakened(a, target) for target in targets for a in actions):
                issues.append(label + "可能被删除或弱化")
            if not negative and _network_conflict(rule, actions):
                issues.append(label + "的本地或离线要求可能与新依赖冲突")
    for i, req in enumerate(spec["requirements"], 1):
        if any(_weakened(a, req["id"].casefold()) for a in actions):
            issues.append("验收需求第%d条可能被删除或弱化" % i)
    return list(dict.fromkeys(issues))
