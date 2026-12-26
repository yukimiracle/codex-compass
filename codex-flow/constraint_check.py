# Modified for Codex Compass 3D to bind conditions to actions and detect conflicting limits.
"""Literal Chinese and English requirement checks. Flag ambiguities for review."""
from decimal import Decimal
import re
from typing import NamedTuple
import unicodedata


class Claim(NamedTuple):
    kind: str
    key: str
    text: str
    topic: str = ""


def _pattern(words):
    return "(?:" + "|".join(map(re.escape, sorted(words, key=len, reverse=True))) + ")"


_OPERATORS = {
    "≥": "≥ >= => 大于等于 大于或等于 不少于 不小于 不低于 不得少于 不得低于 不得小于 不能低于 至少 最少 最低 达到 以上 及以上",
    "≤": "≤ <= =< 小于等于 小于或等于 不超过 不大于 不高于 不得超过 不得大于 不得高于 不能超过 不可超过 不多于 至多 最多 最高 最长 以内 之内 以下 及以下 内",
    ">": "> 超过 大于 多于 高于 必须大于",
    "<": "< 少于 小于 低于 短于",
    "=": "= 等于 恰为",
}
_OP = {word: key for key, words in _OPERATORS.items() for word in words.split()}
_OP_EN = {
    "≥": ("at least", "a minimum of", "minimum of", "no fewer than", "not fewer than",
          "no less than", "not less than", "no lower than", "not below", "not be below",
          "not fall below", "not be less than", "not be fewer than", "not be lower than",
          "greater than or equal to", "at or above"),
    "≤": ("at most", "a maximum of", "maximum of", "no more than", "not more than",
          "no greater than", "not greater than", "no higher than", "not above", "not be above",
          "not exceed", "not to exceed", "cannot exceed", "not exceeding", "not be more than",
          "not be greater than", "not be higher than", "not be over",
          "less than or equal to", "up to", "within", "at or below"),
    ">": ("more than", "greater than", "higher than", "above", "over", "exceed", "exceeds"),
    "<": ("less than", "fewer than", "lower than", "below", "under"),
    "=": ("equal to", "exactly"),
}
_AFTER = {"以上", "以下", "及以上", "及以下", "内", "以内", "之内"}
_AFTER_EN = {"or more": "≥", "or higher": "≥", "or greater": "≥",
             "or fewer": "≤", "or less": "≤", "or lower": "≤"}
_PREFIX = _pattern(set(_OP) - _AFTER)
_ENGLISH_OPS = {word: sign for sign, words in _OP_EN.items() for word in words}
_OP.update(_ENGLISH_OPS)
_OP.update(_AFTER_EN)
_UNIT = {
    "ms": ("秒", ".001"), "毫秒": ("秒", ".001"), "s": ("秒", "1"),
    "秒钟": ("秒", "1"), "分钟": ("秒", "60"), "min": ("秒", "60"),
    "小时": ("秒", "3600"), "h": ("秒", "3600"),
    "个月": ("月", "1"), "个工作日": ("工作日", "1"), "台设备": ("台", "1"),
    "百分比": ("%", "1"), "°c": ("℃", "1"), "°f": ("°F", "1"),
}
for _base, _scale, _names in (
    ("秒", ".001", "millisecond milliseconds msec msecs"),
    ("秒", "1", "second seconds sec secs"),
    ("秒", "60", "minute minutes mins"),
    ("秒", "3600", "hour hours hr hrs"),
    ("秒", "86400", "day days d 天 日"),
    ("秒", "604800", "week weeks wk wks 周"),
    ("月", "1", "month months"),
    ("月", "12", "year years yr yrs 年"),
    ("%", "1", "percent percentage"),
    ("台", "1", "device devices"),
    ("user", "1", "user users"),
    ("request", "1", "request requests"),
    ("connection", "1", "connection connections"),
    ("record", "1", "record records"),
    ("node", "1", "node nodes"),
    ("file", "1", "file files"),
    ("byte", "1", "byte bytes"),
    ("次/秒", "1", "requests/s req/s rps"),
):
    for _name in _names.split():
        _UNIT[_name] = (_base, _scale)
for _name in ("business day", "business days", "working day", "working days"):
    _UNIT[_name] = ("工作日", "1")
for _name in ("calendar day", "calendar days"):
    _UNIT[_name] = ("自然日", "1")
for _name in ("request per second", "requests per second"):
    _UNIT[_name] = ("次/秒", "1")
for _name in ("device", "user", "request", "connection"):
    for _prefix in ("concurrent ", "simultaneous "):
        _UNIT[_prefix + _name] = _UNIT[_prefix + _name + "s"] = ("concurrent " + _name, "1")
for _name in (
    "工作日 自然日 天 月 年 周 秒 次/秒 个/秒 路/秒 次/日 次 台 套 家 项 条 份 辆 人次 人 个 路 页 "
    "组 位 点 支 数 只 并发 % ‰ GB MB KB GiB MiB TB Mbps Gbps kbps Hz kHz MHz GHz "
    "米 厘米 毫米 千米 km cm mm m m2 V W kW kWh dB kg mg"
).split():
    _UNIT.setdefault(_name.lower(), (_name, "1"))
# A short unit such as "s" must not match the first letter of "Scope" or "servers".
_UNITS = _pattern(_UNIT) + r"(?![a-z])"
_SMALL = dict(zip("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                  "fifteen sixteen seventeen eighteen nineteen".split(), range(20)))
_TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
_SCALES = {"hundred": 100, "thousand": 1000, "million": 1000000}
_WORDS = (r"\b(?:" + _pattern(_TENS) + r"(?:[ -]" + _pattern(list(_SMALL)[1:10]) + r")?|" +
          _pattern(_SMALL) + r")(?: " + _pattern(_SCALES) + r")?\b")
_NUMBER = (r"(?:[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)[万亿]?|"
           r"[零一二两三四五六七八九十百千万]{1,9}|" + _WORDS + ")")
_RANGE = re.compile(r"(?<![\d.])(?P<between>\bbetween\s+)?(?P<low>" + _NUMBER +
                    r")\s*(?P<unit>" + _UNITS + r")?\s*(?(between)\band\b|(?:至|到|~|～|[-–—]|\bto\b))"
                    r"\s*(?P<high>" + _NUMBER + r")\s*(?P<end>" + _UNITS + r")", re.I)
_MEASURE = re.compile(
    r"(?<!\d)(?:(?:\b(?:must|shall|should)\s+(?:be\s+)?)?(?:\b(?P<en>" + _pattern(_ENGLISH_OPS) +
    r")\b\s*:?\s*(?:every\s+)?|(?P<op>" + _PREFIX + r")\s*:?\s*))?(?P<n>" + _NUMBER +
    r")\s*(?P<unit>" + _UNITS + r")?\s*(?P<after>及以上|及以下|以上|以下|以内|之内|内(?!容|存|部)|"
    + _pattern(_AFTER_EN) + r"\b)?", re.I)
_HEADER = re.compile(r"\((" + _UNITS + r")\)\s*:?\s*$", re.I)
_STANDARD = re.compile(
    r"(?<![a-z0-9])(?:GB(?:\s*/?\s*T|\s*/\s*Z)?|ISO(?:\s*/\s*IEC)?|IEC|IEEE|"
    r"EN|RFC|(?:GBZ|YY|JGJ|DL|SJ|GA|DB\d+)(?:\s*/\s*T)?)\s*[- ]?\s*"
    r"\d+(?:\.\d+)*(?:\s*[-:]\s*\d+)*(?!\d)", re.I)
_PRODUCT = re.compile(
    r"(?<![a-z0-9])(?P<product>人大金仓|金仓|Kingbase(?:ES)?|达梦|DM8|麒麟|统信(?:UOS)?|UOS|"
    r"Windows(?:\s+Server)?|Linux|Ubuntu|CentOS|macOS|Android|iOS|HarmonyOS|"
    r"openGauss|Oracle|MySQL|SQLite|PostgreSQL|SQL\s*Server|Redis|Java|JDK|Python|Node\.js|"
    r"HTTPs?|TLS|MQTT|Modbus|OPC\s*UA|IPv[46]|TCP|CSV|JSON|PDF|Excel|XLSX|DOCX|PPTX)"
    r"(?![a-z])(?:\s*(?:版本|version\s*)?v?\s*(?P<release>\d+(?:\.\d+)*(?:R\d+)?))?", re.I)
_VERSION = re.compile(r"(?<![a-z0-9])(?:v|(?:版本|version)\s*v?)\s*\d+(?:\.\d+)*(?:R\d+)?|"
                      r"\d+(?:\.\d+){2,}", re.I)
# “能不能” asks a question. Preserve prohibitions after nouns ending in 能,
# such as “功能不能删除” and “性能不能下降”.
_FORBID = re.compile(r"禁止|严禁|不得|不可(?!用性)|不允许|不应(?!用)|"
                     r"(?:必须|务必|应当|须)不(?!仅|但|必|用)|^不(?=通知|发送|上传|下载|启用|开启|删除|保存|报警|告警)|"
                     r"(?:(?<!能)|(?<=[功性节智储产电技动]能))不能|不准|不支持|不兼容|"
                     r"\b(?:(?:must|shall|should|may|can|do|does|will) not|cannot|never|"
                     r"(?:must|should|do|does|ca|wo)n['’]t|prohibit(?:s|ed)?|forbid(?:s|den)?|"
                     r"not (?:allowed|permitted|supported|compatible|support)|unsupported|incompatible|"
                     r"(?:is|are|was|were) not(?= +$)|"
                     r"no(?= [a-z][a-z -]{0,64}\b(?:may|shall|can|must|is to|are to)\b)|"
                     r"no(?= (?:support|uploads?|downloads?|sharing|longer)\b|.{1,40}\bsupport\b))"
                     r"\b(?! (?:only|have to|required|prohibited|forbidden)\b)", re.I)
_MUST = re.compile(r"必须|务必|应当|需要|须|(?<!无)需(?!求)|(?<![响适相对供反效感不])应(?!用|急|答|对|聘|付|届)|"
                   r"\b(?:shall|must|(?:is|are) required to)\b", re.I)
_POST_MUST = re.compile(r"\b(?:is|are) (?:mandatory|required)$", re.I)
_WEAK = re.compile(r"建议|可选|尽量|提议|酌情|无需|不必|不用|可以不|不要求|"
                   r"\b(?:optional(?:ly)?|may|might|should|preferably|recommended|suggested|"
                   r"need not|no need to|not required|not mandatory|not necessary|if possible|"
                   r"(?:do|does)(?: not|n['’]t) have to)\b", re.I)
_WHEN = re.compile(r"(?:若|如果|一旦|除非|只有|仅当|(?<![应适相正恰充])当(?!前|中|地)|在(?=[^,;。\n]{1,32}情况下))"
                   r"([^,;。|\n]{1,60}?)(?:情况下|时(?!间|长|限|钟)|则|才|(?=[,;。|\n]|$))")
# A bare event can introduce the same condition as 当…时. Avoid splitting
# ordinary metric names (响应时间, 采集时长) and phrases such as 同时在线.
_AT_TIME = re.compile(r"^在?([^,;。|\n]{1,40}?)(?<![同及实按适随临小耗延定届])时(?!间|长|限|钟|段|效|延|序|区)")
_START = re.compile(r"(?:自|从|在)?((?:收到|接到|验收|交付|签订|签署|合同|故障|上线|开通|发现|通知).{0,15}?)(?:起|后|之日起)(?=\s*\d)")
_WHEN_EN = re.compile(r"\b(only if|if|when|unless|provided that)\s+(.+?)(?=\s+then\b|$)", re.I)
_COMPAT = re.compile(r"兼容(?!性)|适配|支持(?!度)|遵循|符合|提供|交付|出具|按期提交|国产化部署|"
                     r"\b(?:supports?|compatible with|compl(?:y|ies) with|provide|deliver|submit)\b", re.I)
_TOPICS = {
    "采集": "采集|采样|采数", "响应": "响应|应答|延迟|时延", "保存": "保存|存储|留存|保留|存档",
    "接入": "接入|设备数|在线|连接数", "备份": "备份", "恢复": "恢复", "刷新": "刷新|更新",
    "上传": "上传|上报", "下载": "下载", "准确率": "准确率|正确率", "召回率": "召回率|查全率",
    "可用率": "可用率|可用性", "报警": "告警|报警", "检测": "检测", "并发": "并发",
}
_TOPICS_EN = {
    "采集": "sample|sampling|collection|poll|polling", "响应": "response|latency|respond|delay",
    "保存": "retention|retain|retained|keep|archive|storage|store|stored", "备份": "backup|backups|back up",
    "恢复": "recovery|restore", "刷新": "update|refresh", "上传": "upload", "下载": "download",
    "准确率": "accuracy", "召回率": "recall", "可用率": "availability|uptime",
    "报警": "alert|alarm", "检测": "detection", "并发": "concurrency|concurrent",
    "throughput": "throughput", "timeout": "timeout", "precision": "precision",
    "deletion": "delete|discard|purge", "error rate": "error rate",
}
_TOPIC = re.compile("|".join(_TOPICS.values()) + r"|\b(?:" + "|".join(_TOPICS_EN.values()) + r")\b", re.I)
_ALIASES = {word: key for key, names in _TOPICS.items() for word in names.split("|")}
_ALIASES.update({word: key for key, names in _TOPICS_EN.items() for word in names.split("|")})


def _quantity(number):
    number = number.lower().replace(",", "")
    if number[0].isascii() and number[0].isalpha():
        words = number.replace("-", " ").split()
        factor = _SCALES.get(words[-1], 1)
        return Decimal(sum(_SMALL.get(w, _TENS.get(w, 0)) for w in words) * factor)
    if number[0].isdecimal() or number[0] in "+-.":
        scale = {"万": 10000, "亿": 100000000}.get(number[-1], 1)
        return Decimal(number.rstrip("万亿")) * scale
    total = partial = digit = 0
    for ch in number.replace("两", "二"):
        unit = {"十": 10, "百": 100, "千": 1000, "万": 10000}.get(ch)
        if unit == 10000:
            total += (partial + digit or 1) * unit
            partial = digit = 0
        elif unit:
            partial += (digit or 1) * unit
            digit = 0
        else:
            digit = digit * 10 + "零一二三四五六七八九".index(ch)
    return Decimal(total + partial + digit)


def _topic(clause, measure):
    prior = list(_TOPIC.finditer(clause, max(0, measure.start()-64), measure.start()))
    match = prior[-1] if prior else _TOPIC.search(clause, measure.end(), measure.end()+24)
    return _ALIASES[match.group().lower()] if match else ""


def _measurement(clause, m, op, number, unit):
    base, scale = _UNIT.get((unit or "").lower(), ("", "1"))
    value = _quantity(number) * Decimal(scale)
    key = _OP.get((op or "").lower(), "=") + format(value.normalize(), "f") + base
    return Claim("数值、单位或方向", key, m.group().strip(" :"), _topic(clause, m))


def _measurements(clause):
    # Keep each original range intact for diagnostics, but check both endpoints.
    start = 0
    for m in _RANGE.finditer(clause):
        yield from _singles(clause, start, m.start())
        yield _measurement(clause, m, "≥", m["low"], m["unit"] or m["end"])
        yield _measurement(clause, m, "≤", m["high"], m["end"])
        start = m.end()
    yield from _singles(clause, start, len(clause))


def _singles(clause, start, end):
    for m in _MEASURE.finditer(clause, start, end):
        unit, number = m["unit"], m["n"]
        op = m["en"] or m["op"] or m["after"]
        header = _HEADER.search(clause[max(0, m.start()-15):m.start()])
        if header and not unit:
            unit = header.group(1)
        if not unit and not op:  # Ignore headings, clause numbers and identifiers.
            continue
        if not op and unit in ("项", "组", "台", "条", "点", "人") and re.match(
                "项目|组织|台账|条款|点位|人员", clause[m.start("unit"):]):
            continue
        if not m["op"] and clause[max(0, m.start("n")-5):m.start("n")].rstrip().endswith("第"):
            continue
        yield _measurement(clause, m, op, number, unit)


def _english(words):
    return bool(re.search("[a-z]", words, re.I) and not re.search("[\u4e00-\u9fff]", words))


def _action(words):
    if _english(words):
        words = re.sub(r"^(?:the )?(?:system|platform|application) (?:must|shall) ", "", words, flags=re.I)
        words = re.sub(r"\b(?:a|an|the|must|shall|then)\b", " ", words, flags=re.I)
        return " ".join(words.lower().split())
    words = re.sub(r"\s+|使用|采用|进行|以下|系统|平台|应当|必须|支持|允许|实现|提供", "", words)
    return words.replace("保存", "存储").replace("留存", "存储").replace("告警", "报警").lower()


def _facts(clause):
    rest = clause
    for regex, kind in ((_STANDARD, "标准"), (_PRODUCT, "兼容项"), (_VERSION, "版本")):
        for m in regex.finditer(rest):
            name = m["product"] + (m["release"] or "") if kind == "兼容项" else m.group()
            key = re.sub(r"\s+", "", name.upper()).replace("人大金仓", "金仓")
            if kind == "标准":
                key = re.sub(r"^GBT(?=\d)", "GB/T", key)
            elif kind == "版本":
                key = re.sub(r"^(?:版本|VERSION)V?", "V", key)
            yield Claim(kind, key, m.group())
        rest = regex.sub(lambda m: " " * len(m.group()), rest)
    yield from _measurements(rest)
    for m in _START.finditer(clause):
        yield Claim("条件", _action(m[1]), m.group())


class _Part(NamedTuple):
    raw: str
    action: str
    weak: bool
    forbidden: bool
    claims: list
    guard: str


# Keep thousands separators and decimal/version dots. Scope negation and
# weakening to their own clause, including when several sentences share a row.
_BREAK = re.compile(r"(?<!\d)[,，]|[,，](?!\d{3}(?!\d))|[;；。|\n]|\.(?=\s|$)|\s+then\s+|"
                    r"\s+(?:and|but)\s+(?=(?:must|shall|do not|should|may|never)\b)|$", re.I)


def _parts(text):
    start, consequence, optional = 0, "", False
    for boundary in _BREAK.finditer(text):
        raw = text[start:boundary.start()].strip()
        start = boundary.end()
        if not raw:
            continue
        clause = re.sub(r"[ \t]+", " ", unicodedata.normalize("NFKC", raw).replace("−", "-"))
        claims = list(_facts(clause))
        condition = _WHEN_EN.search(clause)
        chinese = None if condition else (_WHEN.search(clause) or _AT_TIME.search(clause))
        weak = optional or bool(_WEAK.search(clause))
        optional = False
        guard, consequence = consequence, ""
        required = bool(guard)
        if condition or chinese:
            if chinese:
                condition = chinese
                marker = condition.group()
                prefix = ("unless" if marker.startswith("除非") else
                          "only if" if marker.startswith(("只有", "仅当")) else "if")
                guard = prefix + " " + _action(condition[1])
            else:
                marker = condition[1].lower()
                prefix = marker if marker in ("only if", "unless") else "if"
                guard = prefix + " " + _action(condition[2])
            claims.append(Claim("条件", guard, condition.group()))
            clause = (clause[:condition.start()] + clause[condition.end():]).strip()
            required = bool(clause)
            if not clause and boundary.group().strip().lower() in (",", "，", "then"):
                consequence = guard
                optional = weak
        words = _without_bounds(clause)
        negative = list(_FORBID.finditer(words))
        for m in negative:
            action = clause[m.end():].strip()
            phrase = clause[m.start():]
            if not action or action.lower().startswith("be "):
                # Preserve the object in "images must not be deleted".
                action = clause[:m.start()] + action
                phrase = clause
            claims.append(Claim("禁止项", _action(action), phrase))
        if not negative and not weak:
            mandates = list(_MUST.finditer(words))
            post = _POST_MUST.search(words)
            if post:
                claims.append(Claim("强制项", _action(clause[:post.start()]), clause))
            for m in mandates:
                claims.append(Claim("强制项", _action(clause[m.end():]), clause[m.start():]))
            if required and not mandates and not post and clause:
                claims.append(Claim("强制项", _action(clause), clause))
        yield _Part(raw, _action(clause), weak, bool(negative), claims, guard)


def _claims(text):
    for part in _parts(text):
        yield from part.claims


def _without_bounds(clause):
    return _MEASURE.sub(lambda m: " " * len(m.group()) if m["op"] or m["en"] else m.group(), clause)


def extract(text):
    """Return readable source fragments, preserving distinct occurrences."""
    return [x.text for x in _claims(text)]


def obligation(text):
    """Conservative prompt to review potentially normative background rows."""
    return bool(_COMPAT.search(text) or next(_claims(text), None))


def _shared(key, other):
    # A common English object cannot make "upload images" match "delete images".
    if _english(key):
        return key == other
    if key in other or (len(other) >= 2 and other in key):
        return True
    pairs = {key[i:i+2] for i in range(len(key)-1)}
    return bool(pairs) and sum(p in other for p in pairs) >= .6 * len(pairs)


def _predicate(action, facts):
    for fact in facts:
        action = action.replace(_action(fact.text), " ")
    return " ".join(action.strip(" :").split())


_ZH_ACTIONS = re.compile(r"开启|打开|启用|激活|关闭|禁用|停用|上传|下载|存储|保留|删除|清除|清理|备份|通知|报警")
_ZH_SYNONYMS = {"打开": "开启", "启用": "开启", "激活": "开启",
                "停用": "关闭", "禁用": "关闭", "保留": "存储", "清除": "删除", "清理": "删除"}


def _actions(words):
    return {_ZH_SYNONYMS.get(word, word) for word in _ZH_ACTIONS.findall(words)}


def _mandatory(claim, parts):
    # An imperative criterion (e.g. "支持单点登录") need not repeat the modal verb.
    # Numeric and product claims already have a separate exact check.
    facts = [x for x in _facts(claim.text) if x.kind in ("数值、单位或方向", "兼容项", "标准")]
    english = _english(claim.key)
    predicate = _predicate(claim.key, facts)
    actions = _actions(claim.key)
    generic = {"", "be", "support", "supports", "support for", "be compatible with",
               "compatible with", "comply with", "complies with", "be compliant with"}
    for part in parts:
        if part.weak or part.forbidden or not part.action:
            continue
        # A shared product name, number, or long object must not outweigh a
        # reversed verb, e.g. 开启 TLS 1.3 versus 关闭 TLS 1.3.
        if actions:
            if not actions <= _actions(part.action):
                continue
            # Keep the product/version and object with their verb. A second
            # clause may mention the right version with the opposite action.
            if not all(any(_matches(fact, other) for other in part.claims) for fact in facts):
                continue
            target = _predicate(part.action, [x for x in part.claims if x.kind != "强制项"])
            if _shared(_ZH_ACTIONS.sub("", predicate), _ZH_ACTIONS.sub("", target)):
                return True
            continue
        if (_shared(claim.key, part.action) or any(
                c.kind == "强制项" and c.key == claim.key for c in part.claims)):
            return True
        for fact in facts:
            for other in part.claims:
                if not _matches(fact, other):
                    continue
                if not english:
                    return True
                # A shared product or quantity does not imply a shared action.
                target = _predicate(part.action, [x for x in part.claims if x.kind != "强制项"])
                if predicate == target or (predicate in generic and target in generic):
                    return True
    return False


_KINDS_EN = {"数值、单位或方向": "Value, unit or comparison", "兼容项": "Compatibility requirement",
             "标准": "Standard", "版本": "Version", "条件": "Condition", "禁止项": "Prohibition",
             "强制项": "Mandatory requirement"}
_REASONS_EN = {"可能被弱化": "may have been weakened", "可能被否定或弱化": "may have been negated or weakened",
               "缺失或可能被弱化": "missing or possibly weakened", "缺失或变化": "missing or changed"}


def _matches(claim, target):
    if target.kind != claim.kind or (claim.topic and target.topic and claim.topic != target.topic):
        return False
    if claim.kind == "禁止项" and not _actions(claim.key) <= _actions(target.key):
        return False
    return (claim.key == target.key or
            claim.kind in ("禁止项", "条件") and _shared(claim.key, target.key))


class _Limit(NamedTuple):
    scope: tuple
    operator: str
    value: Decimal


def _limit(part, claim):
    if claim.kind != "数值、单位或方向" or not claim.topic or part.weak or part.forbidden:
        return None
    match = re.fullmatch(r"([<>≥≤=])(-?[0-9.]+)(.*)", claim.key)
    if not match:
        return None
    # Keep subject qualifiers. E.g. API latency and DB latency share a topic
    # and unit but must never contribute bounds to the same interval.
    subject = _predicate(part.action, [claim])
    subject = re.sub(r"(?:应为|应|为|\s+is)$", "", subject)
    scope = (part.guard, claim.topic, subject, match[3])
    return _Limit(scope, match[1], Decimal(match[2]))


def _incompatible(a, b):
    if a.scope != b.scope:
        return False
    for low, high in ((a, b), (b, a)):
        if low.operator in "≥>=" and high.operator in "≤<=" and (
                low.value > high.value or
                low.value == high.value and (low.operator == ">" or high.operator == "<")):
            return True
    return False


def _limits(parts):
    for part in parts:
        for claim in part.claims:
            bound = _limit(part, claim)
            if bound:
                yield bound, part.raw


def _opposed(part, claim, parts):
    bound = _limit(part, claim)
    return bool(bound and any(_incompatible(bound, other) for other, _ in _limits(parts)))


def conflicting_limits(text, quotes, lang="zh"):
    """Check cited metrics against their whole file, not unrelated constraints.

    Require the cited bound to exist in the same scope in the full document.
    A partial quote can omit a qualifier or condition that changes its scope.
    """
    cited = {}
    for quote in quotes:
        for bound, _ in _limits(_parts(quote)):
            cited.setdefault(bound.scope, set()).add(bound)
    if not cited:
        return []
    found, conflicts = {}, {}
    for line in text.splitlines():
        if not _TOPIC.search(line):
            continue
        for bound, raw in _limits(_parts(line)):
            wanted = cited.get(bound.scope)
            if not wanted:
                continue
            if bound in wanted:
                found[bound] = raw
            for reference in wanted:
                if _incompatible(reference, bound):
                    conflicts[reference] = raw
    label = "Conflicting limits in the output" if lang == "en" else "交付全文存在冲突限制"
    return [f"{label}: {found[bound][:160]} / {other[:160]}"
            for bound, other in conflicts.items() if bound in found]


def compare(source_text, target_text, lang="zh"):
    """Find source claims absent or changed in the mapped criteria or cited evidence."""
    if source_text == target_text:
        return []
    parts = list(_parts(target_text))
    candidates = [(part, c) for part in parts for c in part.claims]
    issues = []
    for source in _parts(source_text):
        for claim in source.claims:
            if claim.kind == "强制项":
                if _mandatory(claim, (p for p in parts if p.guard == source.guard)):
                    continue
                reason = "缺失或可能被弱化"
            else:
                matches = [(i, part) for i, (part, c) in enumerate(candidates)
                           if part.guard == source.guard and _matches(claim, c)]
                if not matches:
                    reason = "缺失或变化"
                elif not source.weak and any(part.weak for _, part in matches):
                    reason = "可能被弱化"
                elif claim.kind != "条件" and any(part.forbidden != source.forbidden for _, part in matches):
                    reason = "可能被否定或弱化"
                elif claim.kind == "数值、单位或方向" and _opposed(
                        matches[0][1], candidates[matches[0][0]][1], parts):
                    reason = "缺失或变化"
                else:
                    if claim.kind == "数值、单位或方向":
                        candidates.pop(matches[0][0])
                    continue
            if lang == "en":
                issues.append(f"{_KINDS_EN[claim.kind]} {_REASONS_EN[reason]}: {source.raw}")
            else:
                issues.append(claim.kind + reason + "：" + (claim.topic if reason == "缺失或变化" else "") + claim.text)
    return issues
