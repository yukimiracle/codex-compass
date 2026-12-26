# Modified for Codex Compass 3D: validate bounded, anonymized progress counts.
"""Run one advisory, context-free Codex review of a small activity packet."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
import i18n


_CATEGORIES = {
    "goal": ("workflow", "training", "document", "software", "research", "general"),
    "level": ("review", "conflict", "decision"),
    "reason": ("escalation", "boundary", "stagnation", "cost", "change", "budget", "experiment", "permission"),
    "scope": ("bound", "unbound"),
}
_KINDS = "inspect edit evaluate investigate detect segment dataset train costly unknown".split()
_VERDICTS = ["on_track", "unclear", "drifting", "conflict", "stuck"]
_GUARD = "CODEX_FLOW_REVIEW_WORKER"
_PROMPT = """你是独立方向审查员。只分析下方单个模块的事件摘要，不调用任何工具，不读取文件，不执行或批准操作。
goal 是目标类别。history 按时间排序，batch 表示指定了样本，动作也可能尚未执行。
progress 是已核实的进展计数，misses 是缺少进展证据的次数。level 和 reason 仅为规则提示。
若有 signals，表示最近一次全任务快照中关联变更、未归属变更和未通过测试的计数，可能滞后。
不能据此推定本模块造成失败。缺少快照时这些计数未知。
独立判断动作是否推进目标。注意连续升级为准备数据或训练，也要区分计划内训练和不同样本对照。
符合方向选 on_track，证据不足选 unclear，偏航选 drifting，明确冲突选 conflict，停滞选 stuck。
evidence 填最相关的一项事件编号 n。reason 写依据，next 写仅涉及该模块的最小核验或纠偏步骤。
两句分别限三十二个汉字，只使用中文、数字和中文标点。不要返回命令、路径或授权。
"""
_EN_PROMPT = """Independently review this module summary only. No tools, files, commands or authorization.
The goal is a category. History is chronological. A batch indicates a sample. An action may be pending.
Progress counts verified gains. Misses count gaps in evidence. Level and reason are advisory.
Optional signals count associated changes, unassigned changes and tests without a current pass across the task.
The snapshot may be stale. Do not attribute project counts to this module. Absent counts are unknown.
Distinguish planned training and new samples from drift into dataset preparation or training.
Choose on_track, unclear, drifting, conflict or stuck. Use unclear if evidence is insufficient.
Set evidence to the most relevant event number n. Give a reason and one minimal check in next.
Each field must use plain English words, spaces, digits and commas only, up to 120 characters.
"""
_DISABLED = ("shell_tool unified_exec apps plugins browser_use computer_use image_generation "
             "view_image multi_agent multi_agent_v2 memories").split()
_HOST_ENV = set(("PATH PATHEXT SYSTEMROOT WINDIR COMSPEC USERPROFILE HOMEDRIVE HOMEPATH APPDATA "
                 "LOCALAPPDATA PROGRAMDATA TMP TEMP TMPDIR HOME XDG_CONFIG_HOME XDG_STATE_HOME "
                 "XDG_CACHE_HOME XDG_DATA_HOME USER LANG LC_ALL LC_CTYPE CODEX_HOME CODEX_CI "
                 "CODEX_PERMISSION_PROFILE CODEX_SANDBOX CODEX_SANDBOX_NETWORK_DISABLED "
                 "HTTP_PROXY HTTPS_PROXY ALL_PROXY NO_PROXY SSL_CERT_DIR SSL_CERT_FILE "
                 "REQUESTS_CA_BUNDLE").split())


def _count(value):
    return type(value) is int and 0 <= value < 2**53


def _request(packet):
    """An extra field or a free-text value must never cross this boundary."""
    if (type(packet) is not dict or set(packet) - {"signals"} != set(_CATEGORIES) | {"history", "progress", "misses"}
            or any(type(packet[k]) is not str or packet[k] not in v for k, v in _CATEGORIES.items())
            or not _count(packet["progress"]) or not _count(packet["misses"])
            or type(packet["history"]) is not list or not 1 <= len(packet["history"]) <= 32):
        raise ValueError("invalid_packet")
    if "signals" in packet:
        signals = packet["signals"]
        if (type(signals) is not dict or set(signals) != {"associated", "unassigned", "failed_tests"}
                or not all(_count(value) for value in signals.values())):
            raise ValueError("invalid_packet")
    numbers = []
    for event in packet["history"]:
        if (type(event) is not dict or set(event) != {"n", "kind", "batch"}
                or not _count(event["n"]) or event["n"] in numbers
                or type(event["kind"]) is not str or event["kind"] not in _KINDS
                or type(event["batch"]) is not bool):
            raise ValueError("invalid_packet")
        numbers.append(event["n"])
    fields = {"verdict": {"type": "string", "enum": _VERDICTS},
              "reason": {"type": "string"}, "next": {"type": "string"},
              "evidence": {"type": "integer", "enum": numbers}}
    schema = dict(type="object", additionalProperties=False, required=list(fields), properties=fields)
    return (i18n.tr(_PROMPT, _EN_PROMPT) + json.dumps(packet, separators=(",", ":"))).encode("utf-8"), schema


def _command():
    # Windows shutil.which can prefer an executable in the current project.
    name = "codex.exe" if os.name == "nt" else "codex"
    for folder in os.get_exec_path():
        if not os.path.isabs(folder) or Path(folder).resolve() == Path.cwd().resolve():
            continue
        path = Path(folder) / name
        if path.is_file() and os.access(str(path), os.X_OK):
            break
    else:
        raise FileNotFoundError
    args = [str(path), "--no-daemon", "exec", "--strict-config", "--ephemeral",
            "--ignore-user-config", "--no-subagents", "--sandbox", "read-only",
            "--skip-git-repo-check", "--json"]
    for feature in _DISABLED:
        args.extend(("--disable", feature))
    return args + ["--enable", "skip_host_skill_discovery", "-c", "project_doc_max_bytes=0",
                   "-c", "model_reasoning_effort=low", "-c", "web_search=disabled",
                   "-c", "approval_policy=never", "--output-schema", "schema.json", "-"]


def _environment():
    # Preserve host restrictions and proxies. Do not attach the parent thread's
    # tools or silently use an API key supplied to the project instead of login.
    env = {k: v for k, v in os.environ.items() if k.upper() in _HOST_ENV}
    env[_GUARD] = "1"
    return env


@contextmanager
def _process_tree(proc):
    if os.name != "nt":
        try:
            yield
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        return

    # Bind only this process tree before sending stdin. Closing the last job
    # handle also cleans up the reviewer if the hook itself is terminated.
    import ctypes as c

    class Limits(c.Structure):
        _fields_ = [("times", c.c_int64 * 2), ("flags", c.c_uint32), ("working_set", c.c_size_t * 2),
                    ("active", c.c_uint32), ("affinity", c.c_size_t), ("priority", c.c_uint32 * 2),
                    ("io", c.c_uint64 * 6), ("memory", c.c_size_t * 4)]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = c.c_void_p
    job = c.c_void_p(kernel.CreateJobObjectW(None, None))
    if not job:
        raise OSError
    try:
        limits = Limits()
        limits.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if (not kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits))
                or not kernel.AssignProcessToJobObject(job, c.c_void_p(int(proc._handle)))):
            raise OSError
        yield
    finally:
        kernel.CloseHandle(job)


def _run(prompt, schema, timeout):
    deadline = time.monotonic() + timeout
    args = _command()
    with tempfile.TemporaryDirectory(prefix="cf-review-") as cwd, tempfile.TemporaryFile() as out:
        Path(cwd, "schema.json").write_text(json.dumps(schema), encoding="utf-8")
        with subprocess.Popen(args, cwd=cwd, env=_environment(), stdin=subprocess.PIPE,
                              stdout=out, stderr=subprocess.DEVNULL, start_new_session=os.name != "nt",
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            try:
                with _process_tree(proc):
                    proc.communicate(prompt, timeout=max(0, deadline - time.monotonic()))
            finally:
                if proc.poll() is None:
                    proc.kill()
            if proc.returncode:
                raise OSError
        out.seek(0)
        return out.read(65537)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _answer(raw, schema):
    if len(raw) > 65536:
        raise ValueError
    state, answer = "init", None
    for line in raw.decode("utf-8").splitlines():
        event = json.loads(line, object_pairs_hook=_unique)
        kind = event["type"]
        if kind == "thread.started" and state == "init":
            state = "ready"
        elif kind == "turn.started" and state == "ready":
            state = "active"
        elif kind == "turn.completed" and state == "active":
            state = "done"
        elif kind in ("item.started", "item.completed"):
            item = event["item"]
            # An untrusted empty workspace can emit a startup notice.
            if state == "ready" and item["type"] == "error" and kind == "item.completed":
                continue
            if state != "active" or item["type"] not in ("reasoning", "agent_message"):
                raise ValueError
            if item["type"] == "agent_message" and kind == "item.completed":
                if answer is not None:
                    raise ValueError
                answer = json.loads(item["text"], object_pairs_hook=_unique)
        else:
            raise ValueError
    if (state != "done" or type(answer) is not dict or set(answer) != set(schema["required"])
            or answer["verdict"] not in _VERDICTS or not _count(answer["evidence"])
            or answer["evidence"] not in schema["properties"]["evidence"]["enum"]):
        raise ValueError
    for key in ("reason", "next"):
        if not isinstance(answer[key], str):
            raise ValueError
        if i18n.en():
            if (not re.fullmatch(r"[A-Za-z0-9 ,]{2,120}[.]?", answer[key])
                    or not re.search(r"[A-Za-z]{2,}", answer[key])
                    or re.search(r"\b(?:powershell|cmd|bash|sudo|curl|python|execute|approve|authorize)\b",
                                 answer[key], re.I)):
                raise ValueError
            continue
        if (not re.fullmatch(r"[一-鿿0-9 ，。、！？（）《》“”‘’：]{2,64}", answer[key])
                or not re.search(r"[一-鿿]", answer[key])):
            raise ValueError
    return answer


def review(packet, timeout=18):
    """Return one schema-checked advisory or a fixed, non-sensitive failure code."""
    if os.environ.get(_GUARD):
        raise ValueError("recursive")
    if type(timeout) not in (float, int) or not 0 < timeout <= 45:
        raise ValueError("invalid_packet")
    prompt, schema = _request(packet)
    try:
        raw = _run(prompt, schema, timeout)
    except subprocess.TimeoutExpired:
        raise ValueError("timeout") from None
    except (OSError, subprocess.SubprocessError, ValueError, RuntimeError):
        raise ValueError("unavailable") from None
    try:
        return _answer(raw, schema)
    except (TypeError, ValueError, KeyError, RecursionError):
        raise ValueError("invalid_response") from None
