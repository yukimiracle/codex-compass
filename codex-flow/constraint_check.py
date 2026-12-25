"""Literal checks for Chinese requirements. Flag ambiguities for review, never infer approval."""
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
_UNIT = {
    "ms": ("秒", ".001"), "毫秒": ("秒", ".001"), "s": ("秒", "1"),
    "秒钟": ("秒", "1"), "分钟": ("秒", "60"), "min": ("秒", "60"),
    "小时": ("秒", "3600"), "h": ("秒", "3600"), "日": ("天", "1"),
    "个月": ("月", "1"), "个工作日": ("工作日", "1"), "台设备": ("台", "1"),
    "百分比": ("%", "1"), "°C": ("℃", "1"),
}
_UNITS = _pattern(list(_UNIT) + (
    "工作日 自然日 天 月 年 周 秒 次/秒 个/秒 路/秒 次/日 次 台 套 家 项 条 份 辆 人次 人 个 路 页 "
    "组 位 点 支 数 只 并发 % ‰ GB MB KB GiB MiB TB Mbps Gbps kbps Hz kHz MHz GHz "
    "米 厘米 毫米 千米 km cm mm m m2 V W kW kWh dB kg mg"
).split())
_NUMBER = r"(?:[+-]?\d+(?:\.\d+)?[万亿]?|[零一二两三四五六七八九十百千万]{1,9})"
_RANGE = re.compile(r"(?<![\d.])(?P<low>" + _NUMBER + r")\s*(?P<unit>" + _UNITS +
                    r")?\s*(?:至|到|~|～|[-—])\s*(?P<high>" + _NUMBER + r")\s*(?P<end>" + _UNITS + r")")
_MEASURE = re.compile(
    r"(?<!\d)(?:(?P<op>" + _pattern(set(_OP) - {"以上", "以下", "及以上", "及以下", "内", "以内", "之内"}) +
    r")\s*:?\s*)?(?P<n>" + _NUMBER + r")\s*(?P<unit>" + _UNITS +
    r")?\s*(?P<after>及以上|及以下|以上|以下|以内|之内|内(?!容|存|部))?")
_HEADER = re.compile(r"\((" + _UNITS + r")\)\s*:?\s*$")
_STANDARD = re.compile(
    r"(?<![a-z0-9])(?:GB(?:\s*/?\s*T|\s*/\s*Z)?|ISO(?:\s*/\s*IEC)?|IEC|IEEE|"
    r"EN|RFC|(?:GBZ|YY|JGJ|DL|SJ|GA|DB\d+)(?:\s*/\s*T)?)\s*[- ]?\s*"
    r"\d+(?:\.\d+)*(?:\s*[-:]\s*\d+)*(?!\d)", re.I)
_PRODUCT = re.compile(
    r"(?<![a-z0-9])(?:人大金仓|金仓|Kingbase(?:ES)?|达梦|DM8|麒麟|统信(?:UOS)?|UOS|"
    r"Windows(?:\s+Server)?|Linux|Ubuntu|CentOS|macOS|Android|iOS|HarmonyOS|"
    r"openGauss|Oracle|MySQL|SQLite|PostgreSQL|SQL\s*Server|Redis|Java|JDK|Python|"
    r"HTTPs?|TLS|MQTT|Modbus|OPC\s*UA|IPv[46]|TCP|CSV|JSON|PDF|Excel|XLSX|DOCX|PPTX)"
    r"(?![a-z])(?:\s*(?:版本|[vV])?\s*\d+(?:\.\d+)*(?:R\d+)?)?", re.I)
_VERSION = re.compile(r"(?<![a-z0-9])(?:v|版本)\s*\d+(?:\.\d+)*(?:R\d+)?|\d+(?:\.\d+){2,}", re.I)
# “能不能” asks a question. Preserve prohibitions after nouns ending in 能,
# such as “功能不能删除” and “性能不能下降”.
_FORBID = re.compile(r"禁止|严禁|不得|不可(?!用性)|不允许|不应(?!用)|"
                     r"(?:(?<!能)|(?<=[功性节智储产电技动]能))不能|不准|不支持|不兼容")
_MUST = re.compile(r"必须|务必|应当|需要|须|(?<!无)需(?!求)|(?<![响适相对供反效感不])应(?!用|急|答|对|聘|付|届)|"
                   r"shall\b|must\b", re.I)
_WEAK = re.compile(r"建议|可选|尽量|提议|酌情|无需|不必|不用|可以不|不要求|optional\b", re.I)
_WHEN = re.compile(r"(?:若|如果|一旦|除非|只有|仅当|(?<![应适相正恰充])当(?!前|中|地)|在(?=[^,;。\n]{1,32}情况下))"
                   r"([^,;。|\n]{1,60}?)(?:情况下|时(?!间|长|限|钟)|则|才|(?=[,;。|\n]|$))")
_START = re.compile(r"(?:自|从|在)?((?:收到|接到|验收|交付|签订|签署|合同|故障|上线|开通|发现|通知).{0,15}?)(?:起|后|之日起)(?=\s*\d)")
_COMPAT = re.compile(r"兼容(?!性)|适配|支持(?!度)|遵循|符合|提供|交付|出具|按期提交|国产化部署")
_TOPICS = {
    "采集": "采集|采样|采数", "响应": "响应|应答|延迟|时延", "保存": "保存|存储|留存|保留|存档",
    "接入": "接入|设备数|在线|连接数", "备份": "备份", "恢复": "恢复", "刷新": "刷新|更新",
    "上传": "上传|上报", "下载": "下载", "准确率": "准确率|正确率", "召回率": "召回率|查全率",
    "可用率": "可用率|可用性", "报警": "告警|报警", "检测": "检测", "并发": "并发",
}
_TOPIC = re.compile("|".join(_TOPICS.values()))
_ALIASES = {word: key for key, names in _TOPICS.items() for word in names.split("|")}


def _quantity(number):
    if number[0] in "+-0123456789":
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
    prior = list(_TOPIC.finditer(clause, max(0, measure.start()-18), measure.start()))
    match = prior[-1] if prior else _TOPIC.search(clause, measure.end(), measure.end()+10)
    return _ALIASES[match.group()] if match else ""


def _measurements(clause):
    # Preserve both endpoints when the unit is given only once (e.g. 5–10 秒).
    def expand(m):
        return "≥" + m["low"] + (m["unit"] or m["end"]) + " 且 ≤" + m["high"] + m["end"]

    clause = _RANGE.sub(expand, clause)
    for m in _MEASURE.finditer(clause):
        unit, number = m["unit"], m["n"]
        op = m["op"] or m["after"]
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
        base, scale = _UNIT.get(unit, (unit or "", "1"))
        value = _quantity(number) * Decimal(scale)
        key = _OP.get(op, "=") + format(value.normalize(), "f") + base
        yield Claim("数值、单位或方向", key, m.group().strip(" :") + (unit if header and not m["unit"] else ""),
                    _topic(clause, m))


def _action(words):
    words = re.sub(r"\s+|使用|采用|进行|以下|系统|平台|应当|必须|支持|允许|实现|提供", "", words)
    return words.replace("保存", "存储").replace("留存", "存储").replace("告警", "报警").lower()


def _claims(text):
    text = unicodedata.normalize("NFKC", text).replace("−", "-").replace("–", "-")
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    for clause in re.split(r"[,;。|\n]+", text):
        if not clause.strip():
            continue
        rest = clause
        for regex, kind in ((_STANDARD, "标准"), (_PRODUCT, "兼容项"), (_VERSION, "版本")):
            for m in regex.finditer(rest):
                key = re.sub(r"\s+", "", m.group().upper()).replace("人大金仓", "金仓")
                key = re.sub(r"^GBT(?=\d)", "GB/T", key).replace("版本", "V")
                yield Claim(kind, key, m.group())
            rest = regex.sub(lambda m: " " * len(m.group()), rest)
        yield from _measurements(rest)
        for regex in (_WHEN, _START):
            for m in regex.finditer(clause):
                yield Claim("条件", _action(m[1]), m.group())
        # Keep numeric bounds such as 不得超过5秒 distinct from prohibitions.
        words = _without_bounds(clause)
        for m in _FORBID.finditer(words):
            phrase = clause[m.start():m.end()+24]
            yield Claim("禁止项", _action(clause[m.end():m.end()+24]), phrase)
        if not _WEAK.search(words) and not _FORBID.search(words):
            for m in _MUST.finditer(words):
                yield Claim("强制项", _action(clause[m.end():m.end()+24]), clause[m.start():m.end()+24])


def _without_bounds(clause):
    return _MEASURE.sub(lambda m: " " * len(m.group()) if m["op"] else m.group(), clause)


def extract(text):
    """Return readable source fragments, preserving distinct occurrences."""
    return [x.text for x in _claims(text)]


def obligation(text):
    """Conservative prompt to review potentially normative background rows."""
    return bool(_COMPAT.search(text) or next(_claims(text), None))


def _shared(key, other):
    if key in other or (len(other) >= 2 and other in key):
        return True
    pairs = {key[i:i+2] for i in range(len(key)-1)}
    return bool(pairs) and sum(p in other for p in pairs) >= .6 * len(pairs)


def _mandatory(claim, clauses):
    # An imperative criterion (e.g. "支持单点登录") need not repeat the modal verb.
    # Numeric and product claims already have a separate exact check.
    for part in clauses:
        if _WEAK.search(part) or _FORBID.search(_without_bounds(part)):
            continue
        if _shared(claim.key, _action(part)):
            return True
        if (any(_measurements(claim.text)) and any(_measurements(part)) or
                _PRODUCT.search(claim.text) and _PRODUCT.search(part) or
                _STANDARD.search(claim.text) and _STANDARD.search(part)):
            return True
    return False


def compare(source_text, target_text):
    """Find source claims absent or changed in the mapped criteria or cited evidence."""
    if source_text == target_text:
        return []
    clauses = [c.strip() for c in re.split(r"[,，;；。|\n]+", unicodedata.normalize("NFKC", target_text)) if c.strip()]
    candidates = list(_claims(target_text))
    softened = {x.key for c in clauses if _WEAK.search(c) for x in _claims(c)}
    unqualified = not _WEAK.search(source_text)
    positive = not _FORBID.search(_without_bounds(source_text))
    issues = []
    for claim in _claims(source_text):
        if unqualified and claim.key in softened:
            issues.append(claim.kind + "可能被弱化：" + claim.text)
            continue
        if claim.kind in ("兼容项", "标准") and positive:
            if any(_FORBID.search(_without_bounds(c)) and
                   any(x.key == claim.key for x in _claims(c)) for c in clauses):
                issues.append(claim.kind + "可能被否定或弱化：" + claim.text)
                continue
        if claim.kind == "强制项":
            if not _mandatory(claim, clauses):
                issues.append("强制项缺失或可能被弱化：" + claim.text)
            continue
        for i, target in enumerate(candidates):
            if target.kind != claim.kind:
                continue
            if claim.topic and target.topic and claim.topic != target.topic:
                continue
            if claim.key == target.key or (claim.kind in ("禁止项", "条件") and _shared(claim.key, target.key)):
                if claim.kind == "数值、单位或方向":
                    candidates.pop(i)
                break
        else:
            issues.append(claim.kind + "缺失或变化：" + claim.topic + claim.text)
    return issues
