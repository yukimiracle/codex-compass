# Modified for Codex Compass 3D. Use the shared reserved path check.
"""Project-relative ownership for 3C.1. Return registered IDs only, never paths."""
from collections import defaultdict
from pathlib import Path, PureWindowsPath
import re

import activity
import verify
from verify import identifier, nonempty, require


UNKNOWN = (None, None)


def _folders(plan, spec):
    """A root-level deliverable gives no ownership of the rest of the project."""
    folders = defaultdict(set)
    files = {r["id"]: Path(r["file"]) for r in (spec or {}).get("requirements", [])
             if r.get("file")}
    for mid, module in plan["modules"].items():
        for rid in module["requirements"]:
            if rid in files and files[rid].parent.parts:
                folders[files[rid].parent].add(mid)
    return folders


def _deepest(directory, folders):
    while directory.parts:
        if directory in folders:
            return folders[directory]
        directory = directory.parent
    return set()


def _by_name(directory, modules):
    return {mid for mid in modules if mid.casefold() == directory.name.casefold()}


def validate_routes(plan, spec):
    """Existing shared deliverable directories remain valid, but cannot be claimed by a route."""
    modules = plan["modules"]
    folders = _folders(plan, spec)
    files = {Path(r["file"]) for r in spec["requirements"] if r.get("file")}
    routes = {}
    for mid, module in modules.items():
        mapping = module.get("routes", {})
        require(isinstance(mapping, dict), mid + " 的 routes 须为对象")
        for rid, paths in mapping.items():
            identifier(rid)
            require(isinstance(paths, list) and paths and all(map(nonempty, paths)),
                    mid + " 的每条路线须登记至少一个目录")
            for name in paths:
                path = verify.project_file(name)
                require(not re.search(r'[\x00-\x1f*?"<>|$\x60]', name)
                        and (not path.exists() or path.is_dir()), "路线须为项目相对目录")
                directory = path.relative_to(verify.ROOT)
                require(directory not in files and not files.intersection(directory.parents),
                        "交付文件不能作为路线目录")
                require(directory not in routes, "路线目录重复")
                require((_deepest(directory, folders) | _by_name(directory, modules)) <= {mid},
                        "路线与其他模块归属冲突")
                routes[directory] = mid
    for directory in routes:
        require(not any(p in routes for p in directory.parents), "路线目录不得相互覆盖")
    for directory, owners in folders.items():
        for ancestor in directory.parents:
            require(ancestor not in routes or owners == {routes[ancestor]}, "路线覆盖其他模块交付目录")


def _project_path(value, base):
    require(nonempty(value) and not re.search(r'[\x00-\x1f*?"<>|$\x60]', value), "无效路径")
    value = value.replace("\\", "/")
    path = Path(value)
    require(not value.startswith("//") and
            not (PureWindowsPath(value).drive and not path.is_absolute()), "非本项目路径")
    for part in path.parts:
        if part != path.anchor:
            require(part == part.rstrip(" .") and ":" not in part and
                    not verify.reserved(part), "路径歧义")
    return verify.checked(base / path)


def _targets(event, data):
    """Only tool write targets or one actual script. Never infer from prompts or flags."""
    tool = str(event.get("tool_name", "")).lower()
    if tool in ("write", "edit", "multiedit"):
        return [data[k] for k in ("file_path", "path") if k in data]
    if tool == "apply_patch":
        patch = data.get("input") or data.get("patch") or data.get("command")
        if isinstance(patch, str):
            return re.findall(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+?)\r?$",
                              patch, re.M)
        return [data[k] for k in ("file_path", "path") if k in data]
    if tool in ("read", "grep", "glob", "view_image") or event.get("hook_event_name") == "note":
        return []
    if "command" in data or "cmd" in data:
        return [activity.script_path(data[key]) for key in ("command", "cmd") if key in data]
    return []


def _match(path, modules, folders, fallback):
    directory = path.parent
    owners = _deepest(directory, folders) | _by_name(directory, modules)
    matched = [(mid, rid) for mid, module in modules.items()
               for rid, paths in module.get("routes", {}).items()
               for target in paths if Path(target) in path.parents]
    if matched:
        if len(matched) == 1 and owners <= {matched[0][0]}:
            return matched[0]
        return UNKNOWN
    if len(owners) == 1:
        return next(iter(owners)), None
    return UNKNOWN if owners else fallback


def locate(event, plan, spec):
    """Unknown on mixed, ambiguous, linked or out-of-project input. Do not persist tool data."""
    if not plan or not plan.get("modules"):
        return UNKNOWN
    modules = plan["modules"]
    fallback = (next(iter(modules)), None) if len(modules) == 1 else UNKNOWN
    data = event.get("tool_input")
    if not isinstance(data, dict):
        data = {"input": data}
    try:
        targets = _targets(event, data)
        if not targets:
            return fallback
        base = _project_path(event.get("cwd", str(verify.ROOT)), verify.ROOT)
        if "workdir" in data or "cwd" in data:
            bases = {_project_path(data[key], base) for key in ("workdir", "cwd") if key in data}
            if len(bases) != 1:
                return UNKNOWN
            base = bases.pop()
        folders = _folders(plan, spec)
        results = {_match(_project_path(value, base).relative_to(verify.ROOT), modules, folders, fallback)
                   for value in targets}
        return results.pop() if len(results) == 1 else UNKNOWN
    except (OSError, RuntimeError, ValueError):
        return UNKNOWN
