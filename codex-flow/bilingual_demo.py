# Modified for Codex Compass 3D. Use explicit original permissions for both modules.
"""Paired CLI/Hook integration scenarios, fixed review fixtures, no network or GPU jobs."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from install import install
from constraint_check import compare
from routing import classify


# Each column is independently checked against an expected decision.
RULES = [
    ("boundary", "延迟必须至多5毫秒", "延迟必须至少5毫秒",
     "Latency must be at most 5 ms.", "Latency must be at least 5 ms.", False),
    ("minimum", "支持至少1000台设备", "支持至多1000台设备",
     "Support at least 1,000 devices.", "Support at most 1,000 devices.", False),
    ("years", "历史记录至少保存5年", "历史记录至少保存5天",
     "Retain history for at least 5 years.", "Retain history for at least 5 days.", False),
    ("prohibition", "禁止上传用户图片", "上传用户图片",
     "Do not upload customer images.", "Upload customer images.", False),
    ("condition", "如果设备断线，通知值班员", "通知值班员",
     "If the device disconnects, notify the operator.", "Notify the operator.", False),
    ("weaken", "必须支持TLS 1.3", "建议支持TLS 1.3",
     "TLS 1.3 support is mandatory.", "TLS 1.3 support is optional.", False),
    ("equivalent", "延迟不超过5秒", "延迟≤5000毫秒",
     "Latency must not exceed 5 seconds.", "Latency ≤ 5000 ms.", True),
    ("same_units", "留存至少五年", "留存≥5年",
     "Retain history for at least 5 years.", "Retain history for ≥ 5 years.", True),
]
TASKS = [
    ("read_only","只读，解释一下这个项目。","Read only. Explain this project.", "light", True),
    ("engineering","实现跨模块迁移","Implement a cross-module migration.", "engineering", False),
    ("formal","交付满足验收标准的技术方案","Write a technical proposal with acceptance criteria.", "strict", False),
]
BRIEF = {
    "zh": ("交付监控方案", "设备接入不少于1000台。", "采集间隔不超过5秒。", "历史记录至少保存5年。", "禁止上传客户图像。"),
    "en": ("Deliver a monitoring specification", "Support at least 1,000 devices.", "Sampling interval at most 5 seconds.", "Retain history for at least 5 years.", "Do not upload customer images."),
}
MUTATIONS = {
    "zh": ("采集间隔不少于5秒。", "历史记录至少保存5天。", "上传客户图像。", "采集间隔≤5000毫秒。"),
    "en": ("Sampling interval at least 5 seconds.", "Retain history for at least 5 days.", "Upload customer images.", "Sampling interval ≤ 5000 ms."),
}


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


class Trial:
    def __init__(self, root, lang):
        self.root, self.lang = root, lang
        root.mkdir()
        install(root)
        self.folder = root / "work-items" / "PAIR"
        self.env = dict(os.environ, CODEX_THREAD_ID="paired", CODEX_FLOW_HOME=str(root / "profile"),
                        CODEX_FLOW_REVIEW="local", CODEX_FLOW_LANG=lang)

    def run(self, *args, event=None, code=0):
        p = subprocess.run([sys.executable, "-B", "-I", "-X", "utf8",
                            str(self.root / "codex-flow/flow.py"), *args], cwd=self.root, env=self.env,
                           input=json.dumps(event).encode() if event else b"", capture_output=True, timeout=35)
        if p.returncode not in (code if isinstance(code, tuple) else (code,)):
            raise RuntimeError((args, p.returncode, p.stdout.decode()[-400:], p.stderr.decode()[-400:]))
        return p.stdout.decode()

    def register(self, goal, lines, files, terms):
        (self.root / "brief.txt").write_text("\n".join(lines), encoding="utf-8")
        self.run("index", "PAIR", "brief.txt")
        for role in ("a", "b"):
            p = json.loads(self.run("packet", "PAIR", role))
            units = p["originals"]["units"]
            if [u["text"] for u in units] != list(lines):
                raise RuntimeError("Source text was changed")
            save(self.folder / ("extraction_" + role + ".json"), dict(
                reviewer="fixture-" + role, fingerprint=p["fingerprint"],
                decisions={u["id"]: dict(kind="requirement", claims=[u["text"]]) for u in units}))
        self.ids = [u["id"] for u in units]
        self.spec = dict(goal=goal, constraints=[], sources=["brief.txt"],
                         requirements=[dict(id="R"+str(i+1), criterion=line, file=files[i],
                                            check="contains", terms=[terms[i]]) for i, line in enumerate(lines)],
                         coverage={sid: dict(ids=["R"+str(i+1)]) for i, sid in enumerate(self.ids)})
        save(self.folder / "spec.json", self.spec)

    def preflight(self):
        save(self.folder / "spec.json", self.spec)
        return json.loads(self.run("preflight","PAIR",code=(0,1)))

    def hook(self, kind, **data):
        payload = dict(session_id="paired",hook_event_name=kind,cwd=str(self.root),**data)
        result = json.loads(self.run("hook",event=payload))
        if "systemMessage" in result and not result.get("hookSpecificOutput"):
            raise RuntimeError(result)
        return result.get("hookSpecificOutput",{})


def check_delivery(trial, record):
    en = trial.lang == "en"
    goal, *lines = BRIEF[trial.lang]
    terms = ["devices","interval","history","images"] if en else ["设备","间隔","历史","图像"]
    trial.register(goal,lines,["report.txt"]*4,terms)
    edits = MUTATIONS[trial.lang]
    criterion = trial.spec["requirements"][1]
    for name, value, expected in [("changed_bound",edits[0],False), ("converted",edits[3],True),
                                   ("original",lines[1],True)]:
        criterion["criterion"]=value
        result = trial.preflight()
        record("preflight."+name,result["passed"],expected)
        if name=="original" and not result["passed"]:
            raise RuntimeError(result)
    trial.run("start","PAIR")
    target=trial.root/"report.txt"
    def audit(values):
        target.write_text("\n".join(values),encoding="utf-8")
        p=json.loads(trial.run("packet","PAIR","audit"))
        # Deliberately optimistic answer to expose failures missed by a keyword test.
        save(trial.folder/"final_audit.json",dict(reviewer="fixture-auditor",fingerprint=p["fingerprint"],
             extras=[],decisions={sid:dict(kind="satisfied",evidence=[dict(file="report.txt",quote=value)])
                                  for sid,value in zip(trial.ids,values)}))
    def check(name, expected):
        result=json.loads(trial.run("check","PAIR",code=(0,1)))
        if not all(x["status"]=="pass" for x in result["results"] if x["id"].startswith("R")):
            raise RuntimeError("Test must reach the independent evidence check")
        record("audit."+name,result["passed"],expected)
    for name, index, replacement, expected in (
        ("reversed",1,edits[0],False),("wrong_unit",2,edits[1],False),
        ("prohibition_removed",3,edits[2],False),("converted",1,edits[3],True)):
        variant=lines.copy()
        variant[index]=replacement
        audit(variant)
        check(name,expected)
    target.write_text("\n".join(lines),encoding="utf-8")
    check("stale",False)
    audit(lines)
    check("fixed",True)


def check_guard(trial, record):
    en = trial.lang == "en"
    goal = ("Deliver a ComfyUI workflow. Generate images in batches for hands and clothing." if en
            else "交付 ComfyUI 工作流，批量生成手部和服装的对照图。")
    lines = (["Generate images in batches for hands.", "Generate images in batches for clothing."]
             if en else ["批量生成手部对照图。", "批量生成服装对照图。"])
    paths = ["hands/result.txt","cloth/result.txt"]
    trial.register(goal,lines,paths,lines)
    modules={k:dict(title=lines[i],requirements=["R"+str(i+1)],depends=[])
             for i,k in enumerate(["Hands","Cloth"])}
    save(trial.folder/"outline.json",dict(goal=goal, constraints=[], boundaries=[], modules=modules))
    trial.run("start","PAIR")
    trial.hook("UserPromptSubmit",prompt=goal)
    for name,path,expected in [
            ("initial","cloth/batch_generate",True),("diagnose","hands/diagnose",True),
            ("detect","hands/detect",True),("segment","hands/segment",True),
            ("same_route","hands/batch_generate",False),("independent","cloth/batch_generate",True)]:
        entry=trial.root/(path+".py")
        entry.parent.mkdir(exist_ok=True)
        entry.write_text("print('entered')\n",encoding="ascii")
        data=dict(tool_name="Bash",tool_input={"command":"python "+path+".py"})
        verdict=trial.hook("PreToolUse",**data).get("permissionDecision")
        ran=False
        if verdict!="deny":
            raw=subprocess.check_output([sys.executable,"-I","-B","-S",str(entry)],cwd=trial.root,timeout=10)
            ran=raw.strip()==b"entered"
            trial.hook("PostToolUse",tool_response={"exit_code":0},**data)
        record("guard."+name,ran,expected)
    watch=json.loads(trial.run("watch"))
    record("guard.hand_hold",any(h["module"]=="Hands" for h in watch["holds"]),True)
    record("guard.no_cloth_hold",all(h["module"]!="Cloth" for h in watch["holds"]),True)


def exercise():
    results={}
    for lang in ("zh","en"):
        results[lang]={}
        def record(name, observed, expected):
            results[lang][name]=dict(observed=observed,expected=expected,ok=observed==expected)
        for name,zh_a,zh_b,en_a,en_b,ok in RULES:
            a,b=(zh_a,zh_b) if lang=="zh" else (en_a,en_b)
            record("recognition."+name,not compare(a,b),ok)
        for name,zh,en,level,readonly in TASKS:
            route=classify(zh if lang=="zh" else en)
            record("routing."+name,[route["level"], route["readonly"]],[level,readonly])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            check_delivery(Trial(root/"review",lang),record)
            check_guard(Trial(root/"watch",lang),record)
    mismatches=[name for name in results["zh"] if results["zh"][name]["observed"]!=results["en"][name]["observed"]]
    scores={k:sum(row["ok"] for row in v.values()) for k,v in results.items()}
    size=len(results["zh"])
    return dict(cases_per_language=size,correct=scores,differences=mismatches,
                all_expected=not mismatches and min(scores.values())==size,results=results)


if __name__=="__main__":
    data=exercise()
    print(json.dumps(data,indent=2))
    sys.exit(0 if data["all_expected"] else 1)
