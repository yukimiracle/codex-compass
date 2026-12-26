# Modified for Codex Compass 3D: account for combined actions and project maintenance.
"""Reduce hook input to bounded activity labels. No I/O or shell execution.

Match entry points, not words in arguments, file contents or output. This is
a heuristic for review, not a shell interpreter or an authorization boundary.
"""
import hashlib
import re


_ORDER = ("internal", "inspect", "evaluate", "unknown", "edit", "investigate",
          "detect", "segment", "dataset", "train", "costly")
_FLOW = set("list doctor pause submit status watch checkpoint classify experience direction mainline change workspace "
            "start attach check preflight index packet note review hook".split())
_READ = set("cat type ls dir pwd cd echo printf head tail grep rg find findstr wc diff "
            "get-location get-childitem get-content get-item get-command select-string "
            "select-object test-path write-output write-host write-verbose".split())
_WRITE = set("touch cp mv mkdir set-content add-content out-file copy-item new-item "
             "move-item remove-item apply_patch".split())
_SHELL = {"sh", "bash", "zsh", "powershell", "pwsh", "cmd"}
_PREVIEW = {"-h", "--help", "-help", "/?", "--version", "--dry-run", "--dryrun",
            "--dry-run=true", "--dry-run=client", "--dry-run=server", "--dry_run",
            "-whatif", "--collect-only"}


def _label(kind, family="", target=""):
    variant = hashlib.sha256(target.encode("utf-8", "replace")).hexdigest()[:16] if target else ""
    return dict(kind=kind, family=family or kind, high=kind in ("train", "dataset", "costly"),
                batch=bool(variant), variant=variant)


def _strongest(actions):
    """One tool call contributes once. Never let an evaluation hide another action."""
    best = None
    for action in actions:
        if best and best["high"] and action["high"] and best["family"] != action["family"]:
            # Permission to deploy, for example, does not also cover training.
            return _label("costly", "mixed")
        if not best or _ORDER.index(action["kind"]) > _ORDER.index(best["kind"]):
            best = action
    return best or _label("unknown")


def _leaf(value):
    return value.replace("\\", "/").rsplit("/", 1)[-1].lower()


def _target(args, tests):
    for i, arg in enumerate(args):
        flag, sep, value = arg.partition("=")
        if flag in ("--sample", "--sample-id", "--sample_id", "--case", "--case-id",
                    "--target", "--image", "--input") or (tests and flag in ("-k", "--filter")):
            if not sep:
                value = args[i+1] if i+1 < len(args) else ""
            return value if value and not value.startswith("-") else ""
    if tests:
        for arg in args:
            if not arg.startswith("-") and ("::" in arg or re.match(r"^tests?[./\\_:]", arg)):
                return arg
    return ""


def _action(entry, args):
    # Boundaries distinguish train from constraints, SAM from samples, etc.
    name = re.sub(r"\.(?:py|ps1|sh|cmd|bat|exe|js|ts|rb)$", "", entry)
    name = re.sub(r"[.:-]", "_", name)
    words = set(name.split("_"))
    if entry in _READ or words & {"read", "print", "help", "list", "show", "doc", "docs",
                                  "report", "log", "logs", "status", "config", "preview"}:
        return _label("inspect")
    if entry in _WRITE:
        return _label("edit")
    tests = words & {"test", "tests", "pytest", "unittest", "jest", "vitest"}
    # A dedicated test runner or test_*.py is different from train_and_test.py.
    if tests and (words & {"pytest", "unittest", "jest", "vitest"}
                  or name.startswith(("test_", "tests_"))):
        return _label("evaluate", "test", _target(args, True))
    # Limit this exception to exact transport names, never a token elsewhere
    # in a training entry point (e.g. train_model_schedule.py).
    if re.fullmatch(r"train_(?:schedules?|timetables?|times?)", name):
        return _label("unknown")
    training_data = "data" in words and words & {"train", "training"}
    actions = []
    if (training_data or words & {"dataset", "trainset"}) and words & {
            "prepare", "create", "build", "make", "generate", "collect", "preprocess"}:
        actions.append(_label("dataset"))
    if (words & {"train", "training", "retrain", "pretrain", "finetune", "finetuning"} or
            ("fine" in words and words & {"tune", "tuning"})) and not (actions and training_data):
        actions.append(_label("train"))
    if words & {"deploy", "redeploy", "deployment"}:
        actions.append(_label("costly", "deploy"))
    batch = words & {"batch", "bulk"} and words & {
        "run", "job", "inference", "predict", "generate", "generation", "render", "rendering", "process"}
    if batch or name in {"batch", "grid_search", "sweep", "hyperparameter_search", "hyperparameter_sweep"}:
        actions.append(_label("costly", "bulk"))
    if actions:
        return _strongest(actions)
    if tests:
        return _label("evaluate", "test", _target(args, True))
    if words & {"eval", "evaluate", "evaluation", "benchmark", "validate", "score", "compare"}:
        return _label("evaluate", target=_target(args, False))
    if words & {"check", "debug", "diagnose", "diagnosis", "diagnostics", "probe",
                "investigate", "investigation", "analyze", "analyse", "inspect"}:
        return _label("investigate")
    if words & {"segment", "segmentation", "segmenter", "sam", "sam2"}:
        return _label("segment")
    if words & {"detect", "detection", "detector"}:
        return _label("detect")
    return _label("unknown")


def _command(argv, depth, registered=None):
    if depth > 6 or not argv:
        return _label("unknown")
    exe = re.sub(r"\.exe$", "", _leaf(argv[0]))
    args = argv[1:]
    if exe in _SHELL:
        for i, arg in enumerate(args):
            if arg.lower() in ("-c", "-lc", "-command", "/c") and i+1 < len(args):
                return _shell(" ".join(args[i+1:]), depth+1, registered)
    if exe in ("env", "sudo", "nohup", "time", "exec", "uv", "poetry", "npx") or re.match(
            r"^\$?(?:env:)?\w+=", argv[0], flags=re.I):
        i = 0
        while i < len(args) and (args[i] == "run" or args[i].startswith("-") or re.match(r"^\w+=", args[i])):
            i += 1
        return _command(args[i:], depth+1, registered)
    if exe in _SHELL or re.fullmatch(r"python[\d.]*|py|node|ruby", exe):
        i = 0
        while i < len(args) and args[i].startswith("-"):
            if args[i] in ("-c", "-e", "--help", "-h", "--version"):
                return _label("inspect")
            if args[i] == "-m":
                i += 1
                break
            i += 2 if args[i] in ("-X", "-W", "--check-hash-based-pycs") else 1
        if i >= len(args):
            return _label("unknown")
        exe, args = _leaf(args[i]), args[i+1:]
    if exe == "flow.py":
        i = 0
        while i < len(args):
            option, sep, _ = args[i].partition("=")
            if option not in ("--key", "--lang"):
                break
            i += 1 if sep else 2
        return _label("internal" if i < len(args) and args[i] in _FLOW else "unknown")
    if any(a.lower() in _PREVIEW for a in args):
        return _label("inspect")
    if registered:
        # Classify each real invocation, even in a command list. Scope attribution
        # still requires one unambiguous entry for the complete tool call.
        entry = script_path(argv)
        if entry:
            declared = registered(entry)
            if declared:
                return _strongest([_action(exe, args), declared])
    if exe == "git" and args and args[0] in {"status", "diff", "log", "show", "grep", "ls-files"}:
        return _label("inspect")
    if exe in ("accelerate", "torchrun", "torch.distributed.run", "deepspeed"):
        script = next((a for a in args if a.endswith(".py") and not a.startswith("-")), "")
        return _action(_leaf(script), args)
    if exe in ("npm", "pnpm", "yarn", "make", "cargo", "go", "yolo", "docker", "serverless"):
        if args and args[0] in ("run", "stack", "detect", "segment"):
            args = args[1:]
        if args:
            return _action(args[0].lower(), args[1:])
    if args and ((exe in ("kubectl", "terraform") and args[0] == "apply") or
                 (exe == "helm" and args[0] in ("install", "upgrade"))):
        return _label("costly", "deploy")
    return _action(exe, args)


# Keep quotes opaque while splitting pipelines, command lists and PowerShell
# invocation operators. Preserve Windows paths in either shell.
_TOKEN = re.compile(r"""'[^']*'|"(?:[^"\x60\\]|[\\\x60].)*" """
                    r"""|[\\\x60][;&|\s'"#]|\#[^\n]*|[;&|\n]|[ \t\r]+|[^#'"\x60\\;&|\s]+|.""", re.X)


def _parts(command):
    args, word = [], ""
    for match in _TOKEN.finditer(command):
        part = match[0]
        if part in (";", "|", "&", "\n") or part.isspace():
            if word:
                args.append(word)
                word = ""
            if part in (";", "|", "&", "\n") and args:
                yield args
                args = []
        elif part[0] in ("'", '"') and len(part) >= 2:
            word += part[1:-1]
        elif not part.startswith("#"):
            word += part
    if word:
        args.append(word)
    if args:
        yield args


def script_path(command, depth=0):
    """Transient entry point of one simple invocation, never a path in its arguments.

    Attribution needs stronger evidence than action recognition. In particular,
    do not infer an entry from -m, inline code, unknown launcher options, or a
    selection of the strongest command in a pipeline.
    """
    if depth > 6:
        return None
    if isinstance(command, str):
        parts = iter(_parts(command))
        argv = next(parts, [])
        if next(parts, None) is not None:
            return None
    elif isinstance(command, list) and all(isinstance(a, str) for a in command):
        argv = command
    else:
        return None
    if not argv:
        return None
    exe = re.sub(r"\.exe$", "", _leaf(argv[0]))
    args = argv[1:]
    if exe in _SHELL:
        i = 0
        while i < len(args) and args[i].lower() in (
                "-noprofile", "-nologo", "-noninteractive", "-nop", "/d", "/s"):
            i += 1
        if i >= len(args):
            return None
        if args[i].lower() in ("-c", "-lc", "-command", "/c"):
            return script_path(" ".join(args[i+1:]), depth+1)
        if args[i].lower() == "-file":
            i += 1
        return args[i] if i < len(args) and not args[i].startswith("-") else None
    if any(re.search(r"[;&|\r\n<>$\x60]", a) for a in argv):
        return None
    if re.fullmatch(r"python[\d.]*|py|node|ruby", exe):
        i = 0
        while i < len(args) and args[i].startswith("-"):
            flag = args[i]
            i += 1
            if flag == "--":
                break
            if exe in ("node", "ruby"):
                return None
            if flag in ("-X", "-W", "--check-hash-based-pycs"):
                i += 1
            elif not re.fullmatch(r"-[bBdEiIOPqsStuvx]+|-[XW].+|-3(?:\.\d+)?", flag):
                return None
        return args[i] if i < len(args) else None
    if re.search(r"\.(?:py|ps1|sh|cmd|bat|exe|js|ts|rb)$", argv[0], re.I):
        return argv[0]
    return None


def _shell(command, depth=0, registered=None):
    if command.lstrip().startswith("*** Begin Patch"):
        return _label("edit")
    # Ignore literal bodies passed through common multiline input forms.
    command = re.sub(r"@(['\"])\r?\n.*?\r?\n\1@", "''", command, flags=re.S)
    command = re.sub(r"<<-?[ \t]*['\"]?(\w{1,80})['\"]?[ \t]*\r?\n.*?^[ \t]*\1[ \t]*\r?$",
                     "", command, flags=re.M | re.S)
    command = re.sub(r"[\\\x60]\r?\n", "", command)
    return _strongest(_command(part, depth, registered) for part in _parts(command))


# English note actions start a clause. Keep negations, plans and descriptions of
# scripts out of the journal, including "training was skipped" and dry runs.
_NOTE_CONTEXT = re.compile(
    r"\b(?:no|not|never|without|cannot|\w+n['’]t|skip(?:ped)?|cancel(?:led|ed)?|"
    r"stop(?:ped)?|paused?|prohibited|forbidden|will|would|should|might|possible|next|later|"
    r"plans?|planned|planning|proposed|pending|discuss\w*|consider\w*|review\w*|read|"
    r"docs?|documentation|examples?|guides?|tutorials?|scripts?|"
    r"commands?|logs?|reports?|simulat\w*|mock\w*|dry[ -]?run|tests?|tested|testing)\b")
_NOTE_LEAD = re.compile(
    r"^(?:(?:i|we|have|has|am|are|already|just|now|then|started|began|finished|completed|"
    r"ran|running|performed|added|introduced|used|switched to|moved to|enabled|implemented) +)*")
_EN_NOTE = (
    ("dataset", r"(?:prepar(?:e[ds]?|ing)|built|build(?:ing)?|creat(?:ed?|ing)|collect(?:ed|ing)?|"
                r"generat(?:ed?|ing))\b.{0,36}\b(?:data[ -]?sets?|training (?:data|sets?))"),
    ("train", r"(?:(?:model )?(?:re|pre)?train(?:ed|ing)?|fine[ -]?tun(?:ed?|ing))"
              r"(?![ -](?:data|sets?\b|schedules?\b|timetables?\b))"),
    ("deploy", r"(?:re)?deploy(?:ed|ing|ment)?|released to production"),
    ("bulk", r"(?:batch|bulk)[ -](?:image )?(?:generat(?:ed?|ing|ion)|render(?:ed|ing)?|inference)|"
             r"(?:generated|rendered)\b.{0,40}\b(?:in (?:batches|bulk)|batches? of)"),
    ("investigate", r"investigat(?:ed?|ing|ion)|(?:hand )?diagnos(?:ed?|ing|is|tics)|debug(?:ged|ging)?|"
                    r"analy[sz](?:ed?|ing)|probed"),
    ("evaluate", r"evaluat(?:ed?|ing|ion)|validat(?:ed?|ing|ion)|compar(?:ed?|ing)|benchmark(?:ed|ing)?"),
    ("segment", r"(?:\w+[ -]){0,4}(?:segment(?:ed|ing|ation|er)?|sam2?)"),
    ("detect", r"(?:\w+[ -]){0,4}detect(?:ed|ing|ion|or)?"),
)


def _english_note(clause):
    text = " ".join(clause.casefold().split())
    if _NOTE_CONTEXT.search(text):
        return None
    text = _NOTE_LEAD.sub("", text)
    for family, pattern in _EN_NOTE:
        if re.match(r"(?:" + pattern + r")\b", text):
            return _label("costly" if family in ("bulk", "deploy") else family, family)
    return None


def _note(text):
    actions = []
    # Do not split a negated list such as "did not train, deploy or render".
    for clause in re.split(r"[，。；;\n]|(?<=\.)\s+|\s+(?:and then|then|but)\s+|"
                           r"(?:,\s*|\s+and\s+)(?=(?:i|we|then|started|trained|deployed|prepared)\b|[\u4e00-\u9fff])",
                           text, flags=re.I):
        clause = re.sub(r"^(?:已经|已|完成了?|正在|开始|执行|进行|继续|尝试|重新)+", "", clause.strip())
        if re.match(r"不|未|暂不|尚未|没有|禁止|避免|停止|暂停|将|下一步|考虑|查看|阅读|讨论|提及|打印", clause):
            continue
        if re.search(r"文档|示例|计划|说明|方案|教程|脚本|命令|模拟|未执行|不执行|日志|报告|测试|[?？]", clause):
            continue
        if re.match(r"(准备|构建|生成|制作|收集|整理).{0,10}(训练集|数据集|训练数据)", clause):
            actions.append(_label("dataset"))
        elif re.match(r"(训练|微调|预训练|重训)(?:了|新|模型|网络|[A-Za-z]|\s|$)", clause):
            actions.append(_label("train"))
        elif re.match(r"(部署|上线|发布到生产)", clause):
            actions.append(_label("costly", "deploy"))
        elif re.match(r"批量(?:生成|推理|渲染)", clause):
            actions.append(_label("costly", "bulk"))
        elif re.match(r"(排查|调试|分析|诊断|调查)", clause):
            actions.append(_label("investigate"))
        elif re.match(r"(引入|替换|增加|添加|改用|接入|切换|使用|运行)?.{0,8}分割", clause):
            actions.append(_label("segment"))
        elif re.match(r"(引入|替换|增加|添加|改用|接入|切换|使用|运行)?.{0,8}检测", clause):
            actions.append(_label("detect"))
        elif re.match(r"(评测|验证|评估|对照|复验)", clause):
            actions.append(_label("evaluate"))
        else:
            action = _english_note(clause)
            if action:
                actions.append(action)
    return _strongest(actions)


def features(event, registered=None):
    """Return only kind, family, high, batch and a short target digest (or '')."""
    if event.get("hook_event_name") == "note":
        prompt = event.get("prompt")
        return _note(prompt) if isinstance(prompt, str) else _label("unknown")
    tool = str(event.get("tool_name", "")).lower()
    if tool in ("write", "edit", "multiedit", "apply_patch"):
        return _label("edit")
    if tool in ("read", "grep", "glob", "view_image"):
        return _label("inspect")
    data = event.get("tool_input")
    if not isinstance(data, dict):
        return _label("unknown")
    command = data.get("command") or data.get("cmd")
    if isinstance(command, str):
        return _shell(command, registered=registered)
    if isinstance(command, list) and command and all(isinstance(s, str) for s in command):
        return _command(command, 0, registered)
    return _label("inspect" if data.get("file_path") or data.get("path") else "unknown")
