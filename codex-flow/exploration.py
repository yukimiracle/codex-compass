"""Pure, JSON-compatible transitions for one bounded research branch."""
from copy import deepcopy
import unicodedata


_EXPERIMENT = "优先用最小实验验证关键假设，对照退出条件检查结果。"
_REPLAN = "暂停这条分支，回到上级目标，评估退出条件和替代路线。" + _EXPERIMENT


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(label + "须为非空文字")
    return value.strip()


def _positive(value, label):
    if type(value) is not int or value < 1:
        raise ValueError(label + "须为正整数")
    return value


def start(module, hypothesis, experiment, exit_when, budget=5, max_depth=3, patience=2):
    """Start at the parent module. Only an explicit descent adds depth."""
    return dict(module=_text(module, "模块"), hypothesis=_text(hypothesis, "关键假设"),
                experiment=_text(experiment, "最小实验"), exit_when=_text(exit_when, "退出条件"),
                budget=_positive(budget, "探索预算"), max_depth=_positive(max_depth, "深度上限"),
                patience=_positive(patience, "连续无进展上限"), steps=[], spent=0, depth=0,
                stagnant=0, status="active", reason="", advice=_EXPERIMENT)


def pause(branch, reason):
    """An independent review or scope boundary can halt even a productive branch."""
    reason = _text(reason, "暂停原因")
    updated = deepcopy(branch)
    if branch["status"] == "paused" and reason != branch["reason"]:
        reason = branch["reason"] + "、" + reason
    updated.update(status="paused", reason=reason, advice=reason + "。" + _REPLAN)
    return updated


def _key(text):
    # Compare observations, ignoring superficial formatting. Assessing the truth
    # of a claim and the relevance of a decision still requires a reviewer.
    compact = "".join(unicodedata.normalize("NFKC", text).casefold().split())
    return compact.replace("’", "'").replace("->", "→").rstrip(".。!")


def _step(branch, action, deeper, evidence, result, cost):
    if result not in ("none", "gain", "learning", "wait"):
        raise ValueError("结果须为 none、gain、learning 或 wait")
    if type(deeper) is not bool or not isinstance(evidence, str):
        raise ValueError("深入标记须为布尔值，证据须为文字")
    observation = evidence.strip()
    decision = ""
    if result == "learning":
        observation, _, decision = observation.replace("->", "→").rpartition("→")
        if not _key(observation) or not _key(decision) or _key(observation) == _key(decision):
            raise ValueError("learning 需说明新证据和改变后的下一步，请写作“观察结果 → 新决策”")
    key = _key(observation)
    if result == "gain" and not key:
        raise ValueError("gain 需提供新证据")
    # Reusing the entire learning note under a gain label is also repetition.
    keys = {key, _key(evidence)}
    repeated = bool(key) and any(_key(row["observation"]) in keys or _key(row["evidence"]) in keys
                                 for row in branch["steps"])
    return dict(action=_text(action, "探索动作"), deeper=deeper, cost=_positive(cost, "本步成本"),
                result=result, evidence=evidence.strip(), observation=observation.strip(),
                decision=decision.strip(), repeated=repeated,
                progress=result in ("gain", "learning") and not repeated)


def advance(branch, action, *, deeper=False, evidence="", result="none", cost=1):
    """Account for an observed step. Waits consume budget without clearing a stall."""
    if branch["status"] not in ("active", "warning"):
        raise ValueError("分支已暂停或不可用，请先复核方向，退出或重新规划")
    step = _step(branch, action, deeper, evidence, result, cost)
    updated = deepcopy(branch)
    updated["steps"].append(step)
    updated["spent"] += step["cost"]
    updated["depth"] += int(deeper)
    if step["progress"]:
        updated["stagnant"] = 0
    elif result != "wait":
        updated["stagnant"] += 1

    stops, warnings = [], []
    for count, limit, label in (("spent", "budget", "探索预算"),
                                ("depth", "max_depth", "深度上限"),
                                ("stagnant", "patience", "连续无进展上限")):
        used, cap = updated[count], updated[limit]
        if used >= cap:
            stops.append(f"已达到{label}（{used}/{cap}）")
        elif used and (used == cap - 1 or count == "stagnant"):
            warnings.append(f"{label}（{used}/{cap}）")
    if step["repeated"]:
        warnings.append("重复证据不计进展")
    if result == "wait":
        warnings.append("等待占用预算，请核实依赖")
    if stops:
        return pause(updated, "、".join(stops))
    reason = "、".join(warnings)
    updated.update(status="warning" if warnings else "active", reason=reason,
                   advice=(reason + "。" if reason else "") + _EXPERIMENT)
    return updated
