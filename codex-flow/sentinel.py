"""3C.1 scoped activity journal, preflight and bounded reviewer dispatch."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import activity
import i18n
import direction
import outline
import scope
from verify import ROOT, LOCAL, checked, item, read_json, write_json, require

LEVEL = dict(normal="正常", watch="轻微偏移", review="疑似偏航",
             conflict="明确冲突", decision="涉及总体目标改变")
WHY = dict(escalation="多次从排查转向新的检测或分割方法",
           cost="高成本入口缺少对应范围依据", boundary="触及已登记边界或约束",
           stagnation="长期未见新增验收依据", change="需要核对目标变更",
           budget="全局高成本操作预算已耗尽", legacy="既有风险尚未定位或复核",
           experiment="已执行高成本探索，需核对本模块的实际收益与探索预算",
           paused="探索已暂停", unknown="无法确认操作归属")
RANK = list(LEVEL)
CHAIN = {"investigate", "detect", "segment"}
LABELS = dict(dataset="准备训练集", train="训练模型", deploy="部署到生产", bulk="批量生成")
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


def category(text):
    if "train" in _families(text)[0]:
        return "training"
    for key, token in (("workflow","工作流|comfyui|workflow"),
                       ("software",r"代码|软件|系统|开发|\b(?:software|code|app|system)\b"),
                       ("document",r"报告|文档|论文|\b(?:documents?|documentation|reports?|papers?)\b"),
                       ("research",r"研究|调研|\b(?:research|survey)\b")):
        if re.search(token, text, re.I):
            return key
    return "general"


def path_of(name, key):
    if name:
        return checked(item(name) / "sentinel.json")
    require(key == "local" or re.fullmatch("[0-9a-f]{16}", key), "无效会话键")
    return checked(LOCAL / "sentinel" / (key + ".json"))


def get(name, key):
    path = path_of(name, key)
    if path.exists():
        s = read_json(path)
        for job in s["reviews"]:
            if job["status"] == "pending" and time.time()-job["time"] > 50:
                job["status"] = "timeout"
        if s.get("version") == "3C":
            s.update(version="3C.1",tracks={},holds=[],admitted=0)
            if s["level"] in ("review","conflict","decision") or s.get("chain_hold"):
                s["holds"].append(dict(scope="project",module=None,route=None,level=s["level"],
                                       reason="legacy",n=s["n"]))
        return s
    return dict(version="3C.1", n=0, level="normal", history=[], seen=[], variants=[],
                misses=0, progress=0, last_gain=0, reviews=[], alarms=0, denied=0, action=0,
                tracks={},holds=[],admitted=0)


@contextmanager
def _locked(name, key, existing=False):
    path = path_of(name, key)
    if not existing:
        path.parent.mkdir(parents=True, exist_ok=True)
    lock = checked(path.with_suffix(".lock"))
    for _ in range(40):
        try:
            with lock.open("x"):
                pass
            break
        except FileExistsError:
            time.sleep(.025)
    else:
        raise ValueError("3C 监督记录忙，请复查")
    try:
        if existing and not path.is_file():
            raise FileNotFoundError
        state = get(name, key)
        yield state
        write_json(path, state)
    finally:
        lock.unlink()


def _track_id(module, route):
    # All components are outline identifiers, not filenames.
    return (module or "*") + "/" + (route or "*")


def _track(s, module, route):
    return s["tracks"].setdefault(_track_id(module,route),
        dict(module=module,route=route,history=[],variants=[],n=0,misses=0,progress=0,
             last_gain=0,level="normal",action=0))


def _gain(s, report, d, spec):
    if not report or report.get("error") or report.get("draft"):
        return
    passed = {r["id"]:r["file"] for r in report["results"]
              if r.get("file") and r.get("sha256") and r["status"]=="pass"}
    new = set(passed).difference(s["seen"]) if "baseline" in s else set()
    s.update(baseline=True, seen=sorted(set(passed).union(s["seen"])))
    if not new:
        return
    s.update(progress=s["progress"]+len(new), misses=0, last_gain=s["n"], variants=[], next_check=24)
    if not d:
        return
    plan = d["plan"]
    for rid in new:
        owners = [m for m,v in plan["modules"].items() if rid in v["requirements"]]
        if len(owners)!=1:
            continue
        module = owners[0]
        event = {"tool_name":"Write","tool_input":{"path":passed[rid]}}
        matched,route = scope.locate(event,plan,spec)
        t = _track(s,module,route if matched==module else None)
        t.update(progress=t["progress"]+1,misses=0,last_gain=s["n"],variants=[],next_check=24)
        if t["level"]=="watch":
            t["level"]="normal"
    _summary(s)


def progress(name, report):
    if not name or not report or report.get("draft") or report.get("error"):
        return
    with _locked(name,None) as s:
        _,d,spec = _plan(name,"general")
        _gain(s,report,d,spec)


def _plan(name, hint):
    if not name or not direction._path(name).is_file():
        return hint, None, None
    d, _ = direction._read(name)
    spec = read_json(checked(item(name) / "spec.json"))
    return category(d["plan"]["goal"]), d, spec


def _cost(f, d, spec):
    """Check the approved goal independently of the risk overlay."""
    if not f["high"]:
        return None
    if f["family"]=="mixed":
        return "cost"
    if d:
        plan = d["plan"]
        if outline.detect(plan,LABELS[f["family"]],spec):
            return "boundary"
        families = {f["family"]}
        if f["kind"]=="dataset":
            families.add("train")
        allowed, excluded = _families(plan["goal"])
        for text in plan["boundaries"]:
            excluded.update(_families(text, boundary=True)[1])
        for text in plan["constraints"] + [r["criterion"] for r in spec["requirements"]]:
            excluded.update(_families(text)[1])
        if families & excluded:
            return "boundary"
        if families & allowed:
            return None
    return "cost"


def _location(module,route,level,reason,n):
    if not module or reason in ("boundary","budget","change","legacy"):
        kind,module,route = "project",None,None
    elif reason=="escalation":
        kind = "branch"
    else:
        kind,route = "module",None
    return dict(scope=kind,module=module,route=route,level=level,reason=reason,n=n)


def _label(r):
    if r["scope"]=="project":
        return "项目级"
    if r["scope"]=="module":
        return "模块级 " + r["module"]
    return "分支级 " + r["module"] + "/" + (r.get("route") or "隐性探索")


def _summary(s):
    """Keep the old watch summary while retaining every independent hold."""
    candidates = s["holds"] + [t for t in s["tracks"].values() if t["level"]=="watch"]
    s["chain_hold"] = any(h["reason"]=="escalation" for h in s["holds"])
    if not candidates:
        s.update(level="normal",action=0)
        s.pop("reason",None)
        s.pop("focus",None)
        return
    focus=max(candidates,key=lambda r:(RANK.index(r["level"]),r.get("action",r["n"])))
    s.update(level=focus["level"],reason=focus["reason"],action=focus.get("action",focus["n"]),
             focus=_track_id(focus["module"],focus["route"]))


def _restriction(s,d,module,route,high):
    # The direction record is the checksummed copy. Neither a lost journal nor
    # a historical unscoped signal can silently narrow the effective gate.
    risks = list(s["holds"])
    if d:
        risks.extend(direction.scoped_risks(d).values())
        if d["abandoned"] or d["proposal"]:
            risks.append(_location(None,None,"decision","change",s["n"]))
        branch=d.get("branch")
        if branch and branch["status"]=="paused":
            risks.append(_location(branch["module"],None,"review","paused",s["n"]))
    for r in sorted(risks,key=lambda x:("project","module","branch").index(x["scope"])):
        if not high and r.get("reason") not in ("escalation","paused","legacy"):
            continue
        if not d or direction.affects(d["plan"],r,module,route):
            return r
    return None


def _activity(s, f, event):
    s["n"] += 1
    code = event.get("tool_response")
    ok = isinstance(code, dict) and code.get("exit_code") == 0
    varied = (f["batch"] and ok and f["variant"] not in s["variants"] and len(s["variants"]) < 64)
    if varied:
        s["variants"].append(f["variant"])
    else:
        s["misses"] += 1
    row = dict(n=s["n"], kind=f["kind"], batch=bool(varied))
    s["history"] = (s["history"] + [row])[-32:]


def _signal(s, f, goal, cost, trigger, change):
    if change:
        return "decision", "change"
    if cost=="budget":
        return "conflict",cost
    if trigger or cost == "boundary":
        return "conflict", "boundary"
    if cost:
        return "review", cost
    # Only a related action can escalate this chain. Interleaved reads and edits
    # contribute to the backstop but cannot erase the series.
    since = max(s.get("resolved", 0), s["last_gain"])
    seq = [x["kind"] for x in s["history"] if x["n"] > since and x["kind"] in CHAIN][-5:]
    if (goal != "training" and f["kind"] in ("detect", "segment") and
            len(seq) >= 2 and sum(x in ("detect","segment") for x in seq) >= 1):
        if len(seq) >= 3 and sum(x in ("detect","segment") for x in seq) >= 2:
            return "review", "escalation"
        if s["misses"] < s.get("next_check", 24):
            return "watch", "escalation"
    if s["misses"] >= s.get("next_check", 24):
        return "review", "stagnation"
    return "normal", None


def _packet(s, name):
    return dict(goal=s["goal"], scope="bound" if name else "unbound",
                history=list(s["history"]), level=s["level"], reason=s["reason"],
                progress=s["progress"], misses=s["misses"])


def _reserve(s, name, track=None):
    now = time.time()
    calls = [t for t in s.get("calls", []) if t > now-86400]
    mode = "local" if os.getenv("CODEX_FLOW_REVIEW") == "local" else "codex"
    if len(calls) >= 3:
        mode = "budget"
    view=track or s
    job = dict(id=s["alarms"], time=now, n=s["n"], mode=mode, status="pending" if mode=="codex" else "rules",
               reason=view["reason"], level=view["level"])
    if track:
        job["track"]=_track_id(track["module"],track["route"])
        track["last_job"]=s["alarms"]
        for old in s["reviews"]:
            if old.get("track")==job["track"]:
                old["stale"]=True
    # Keep the actual call timestamps separate from the bounded display log.
    s["calls"] = calls + ([now] if mode == "codex" else [])
    s["reviews"] = (s["reviews"]+[job])[-12:]
    return _packet(view, name) if mode == "codex" else None


def _record(name, key, packet, ticket, result):
    with _locked(name, key, existing=True) as s:
        for job in s["reviews"]:
            if (job["id"],job["time"]) == tuple(ticket) and job["status"] == "pending":
                view=s.get("tracks",{}).get(job.get("track"),s)
                job.update(result, stale=bool(job.get("stale") or
                           view.get("last_job",s["alarms"]) != job["id"] or view["level"]=="normal"
                           or view["progress"] != packet["progress"] or s["goal"] != packet["goal"]))
                break


def _dispatch(name, key, packet, ticket):
    # Consume one reserved request. The worker cannot open the gate or mutate a plan.
    s = get(name,key)
    if not any([job["id"],job["time"]] == ticket and job["status"] == "pending"
               and job["mode"] == "codex" for job in s["reviews"]):
        return
    start = time.monotonic()
    try:
        import review_worker
        result = dict(status="completed", result=review_worker.review(packet, timeout=40))
    except Exception as error:
        reason = str(error)
        result = dict(status=reason if reason in ("offline","unavailable","timeout","invalid_packet",
                      "invalid_response","recursive") else "unavailable")
    result["seconds"] = round(time.monotonic()-start,2)
    _record(name,key,packet,ticket,result)


def _launch(name,key,packet,ticket):
    # Avoid a network wait in a synchronous hook. No inherited stdout/stderr
    # pipe can hold the client open. Never run a command supplied by the task.
    data = json.dumps([name,key,packet,ticket]).encode()
    try:
        proc = subprocess.Popen([sys.executable,"-I","-B","-X","utf8",str(Path(__file__).resolve()),"--dispatch"],
            env=dict(os.environ, CODEX_FLOW_LANG=i18n.language),
            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0), start_new_session=os.name!="nt")
        with proc.stdin:
            proc.stdin.write(data)
    except OSError:
        _record(name,key,packet,ticket,dict(status="unavailable"))


def message(s, track=None):
    if s["level"] == "normal":
        return ""
    key=(_track_id(track["module"],track["route"]) if track else s.get("focus"))
    view=track or s
    msg = "3C " + LEVEL[view["level"]] + "，" + WHY[view["reason"]] + "。"
    if i18n.en():
        return i18n.risk_message(s, view, key)
    if view["level"]=="watch":
        return msg + "先用相同条件对比原目标收益。"
    scopes=list(dict.fromkeys(_label(h) for h in s["holds"]))
    if scopes:
        msg += "限制范围 " + "、".join(scopes[:5]) + "。"
    msg += "暂停扩展受影响路线，先做最小对照。可继续无关且在范围内的工作。"
    if s["level"]=="decision":
        msg += "保持原目标，请用户决定变更。"
    job=next((j for j in reversed(s["reviews"]) if j.get("track")==key),None)
    if job:
        if job.get("stale"):
            msg += "该审查已过期，先按本地规则处理。"
        elif job.get("result"):
            r=job["result"]
            msg += ("独立 Agent 对事件 %d 的建议（仅作参考）" % r["evidence"])+r["verdict"]+"，"+r["next"][:150]
        elif job["status"]=="pending":
            msg += "独立 Agent 正在后台审查，可用 watch 查看。"
        else:
            msg += "本地规则生效，独立 Agent 未出有效结论（"+job["status"]+"）。"
    return msg


def resolve(name):
    """A scoped approval must not lift a sibling, ancestor or global restriction."""
    if not direction._path(name).exists() or not path_of(name,None).exists():
        return
    with _locked(name,None) as s:
        d,_ = direction._read(name)
        last=d["log"][-1]
        if last["kind"]!="judgment" or last["review"]["verdict"]!="on_track":
            return
        target=last.get("target")
        def covered(row):
            if not target:
                return True
            return (row.get("module")==target["module"] and
                    (not target["route"] or row.get("route")==target["route"]))
        s["holds"]=[r for r in s["holds"] if not covered(r)]
        for key,t in s["tracks"].items():
            if covered(t):
                t.update(level="normal",resolved=s["n"],next_check=t["misses"]+24)
                t.pop("cost_reviewed",None)
                for j in s["reviews"]:
                    if j.get("track")==key:
                        j["stale"]=True
        _summary(s)


def _hold(name,s,r,what):
    if any(all(r[k]==h[k] for k in ("scope","module","route","reason")) for h in s["holds"]):
        return False
    if name and direction._path(name).is_file():
        d,token=direction._read(name)
        label=("3C "+LEVEL[r["level"]] + "，"+WHY[r["reason"]]+"。"+_label(r)+
               "，暂停受影响的扩展操作并复核。")
        if direction._risk(d,[label],what,r):
            direction._save(name,d,token)
    s["holds"].append(r)
    return True


def _decision(s,module,route,allowed,reason,limit=None):
    s["last_decision"]=dict(module=module,route=route,allowed=allowed,reason=reason)
    if limit is not None:
        s["last_decision"]["budget"]=limit
    if not allowed:
        s["denied"]+=1


def independent_turn(name,s,mark):
    """Only an entirely independent, observed turn can skip a repeated Stop."""
    if not mark or not s or not name or not s["holds"]:
        return False
    n,denials,alarms=mark
    if s["denied"]!=denials or s["alarms"]!=alarms or not 0<s["n"]-n<=32:
        return False
    d,_=direction._read(name)
    affected=[t for t in s["tracks"].values() if t["n"]>n]
    return bool(affected) and all(t["module"] and not _restriction(
        s,d,t["module"],t["route"],True) for t in affected)


def observe(name, key, event, report=None, hint="general", change=False, trigger=False):
    """Return (context, deny). Route and reserve under one short task lock."""
    what=event["hook_event_name"]
    pre=what=="PreToolUse"
    f=activity.features(event)
    if f["kind"]=="internal":
        return "",False
    if pre and not f["high"] and f["kind"] not in ("detect","segment"):
        return "",False
    if what=="UserPromptSubmit" and not (change or trigger):
        return "",False
    packet=None
    held_cost=False
    with _locked(name,key) as s:
        goal,d,spec=_plan(name,hint)
        plan=d["plan"] if d else None
        module,route=scope.locate(event,plan,spec)
        cost=_cost(f,d,spec)
        if trigger and d and what != "UserPromptSubmit":
            # A step/milestone can change while another module has pending risks.
            trigger=any(r["scope"]=="project" for r in direction.scoped_risks(d).values())
        if (what=="PostToolUse" and f["high"] and not cost and d and d.get("branch")
                and (not module or module==d["branch"]["module"])):
            cost="experiment"
        hold=_restriction(s,d,module,route,f["high"])
        limit=plan.get("cost_budget") if plan else None
        if pre:
            if f["high"] and cost!="boundary" and limit is not None and s["admitted"]>=limit:
                cost="budget"
            # Existing holds never create a new risk in a downstream caller.
            if hold and not cost:
                _decision(s,module,route,False,"hold",limit)
                s["last_decision"]["blocked_by"]=hold
                # A new kind of evidence on the original route merits one further
                # review. It must never broaden the restriction to the whole module.
                t=s["tracks"].get(_track_id(module,route))
                held_cost=bool(f["high"] and t and t.get("reason")=="escalation" and
                               not t.get("cost_reviewed") and hold.get("reason")=="escalation")
                if not held_cost:
                    if i18n.en():
                        return ("3C.2 Hold for " + i18n.scope_text(hold) + ". " +
                                i18n.WHY.get(hold.get("reason"), "Pending review") +
                                ". Verify this route before retrying."), True
                    return ("3C.1 "+_label(hold)+"仍受限制，"+
                            WHY.get(hold.get("reason"),"方向待复核")+"。先复验该路线，其他独立模块可继续。"),True
            elif not cost:
                if f["high"] and not module:
                    _decision(s,module,route,False,"unknown",limit)
                    return i18n.tr("3C.1 高成本入口归属不明，先核对模块、路线与依赖。",
                                   "3C.2 Unknown high-cost entry point. Verify the module, route and dependencies."),True
                if f["high"]:
                    s["admitted"]+=1
                    _decision(s,module,route,True,"in_scope",limit)
                return "",False
            else:
                _decision(s,module,route,False,cost,limit)

        # A global constraint escapes the local track even if detected inside one module.
        if change or trigger or cost in ("boundary","budget"):
            module=route=None
        s["goal"]=goal
        _activity(s,f,event)
        t=_track(s,module,route)
        t.update(n=s["n"]-1,goal=goal)
        _activity(t,f,event)
        _gain(s,report,d,spec)
        level,reason=("review","escalation") if held_cost else _signal(t,f,goal,cost,trigger,change)
        fresh=RANK.index(level)>RANK.index(t["level"])
        if level=="watch" and fresh:
            t.update(level=level,reason=reason,action=s["n"])
        if level in ("review","conflict","decision"):
            r=_location(module,route,level,reason,s["n"])
            fresh=held_cost or _hold(name,s,r,what)
            if fresh:
                t.update(level=level,reason=reason,action=s["n"])
                if held_cost:
                    t["cost_reviewed"]=True
                elif pre:
                    s["last_decision"]["blocked_by"]=r
                s["alarms"]+=1
                packet=_reserve(s,name,t)
                ticket=[s["alarms"],s["reviews"][-1]["time"]]
        _summary(s)
        active=fresh or pre or (t["level"] in ("review","conflict","decision") and
               (cost or f["kind"] in CHAIN or s["n"]%8==0))
    if packet:
        _launch(name,key,packet,ticket)
        s=get(name,key)
        t=s["tracks"].get(_track_id(module,route),t)
    if not active:
        return "",False
    return message(s,t) or (i18n.tr("3C.1 本次操作需复核。", "3C.2 Review required.") if pre else ""),pre


if __name__ == "__main__" and sys.argv[1:] == ["--dispatch"]:
    _dispatch(*json.loads(sys.stdin.buffer.read(8192)))
