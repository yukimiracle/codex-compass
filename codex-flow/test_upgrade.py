# Modified for Codex Compass 3D. Include the new payload in upgrade checks.
"""Exercise the installer using synthetic projects, never a live .codex/ directory."""
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import install

V3C_FILES = ("activity.py", "sentinel.py", "review_worker.py", "test_activity.py",
             "test_sentinel.py", "test_worker.py", "GUIDE-3C.md")
I18N_FILES = ("i18n.py", "bilingual_demo.py", "test_i18n.py", "GUIDE-3C.2.md")
NEW_FILES = ("scope.py", "test_scope.py", "test_isolation.py", "GUIDE-3C.1.md")


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


class Upgrade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "已有项目"
        self.target = self.root / "codex-flow"
        self.target.mkdir(parents=True)
        self.package = self.root.parent / "release"
        self.package.mkdir()
        self.license = (install.SOURCE / "LICENSE").read_bytes()
        for name in install.FILES:
            (self.package / name).write_bytes(self.license if name == "LICENSE" else b"new text\n")
        self.guide = self.root / "AGENTS.md"
        self.prefix = b"\xef\xbb\xbfkeep me\n"
        self.suffix = b"\r\ncustom\n"
        self.guide.write_bytes(self.block(b"old text"))
        self.hooks = self.root / ".codex" / "hooks.json"
        self.hooks.parent.mkdir()
        self.hooks.write_bytes(install._config(None, install.hook_command(self.root)))

        # Use a small stand-in for the previous rules and entry point. The
        # .gitignore fixture below exercises an actual shipped 2.0 fingerprint.
        old = {"AGENTS.fragment.md": fingerprint(b"old text\n"),
               "flow.py": fingerprint(b"previous version\n")}
        for context in (patch.object(install, "SOURCE", self.package), patch.dict(install.V20, old)):
            context.start()
            self.addCleanup(context.stop)

    def block(self, body):
        return (self.prefix + install.BEGIN.encode() + b"\r\n" + body +
                b"\r\n" + install.END.encode() + self.suffix)

    def assert_added_hooks(self, before, *events):
        after = json.loads(self.hooks.read_bytes())
        for event in events:
            handler = dict(type="command", command=install.hook_command(self.root),
                           statusMessage=f"codex-flow {event}", timeout=30)
            self.assertEqual(after["hooks"].pop(event), [
                dict(matcher="^(Bash|Write|Edit|apply_patch)$", hooks=[handler])])
        self.assertEqual(after, before)

    def test_clean_install_only_writes_template_guidance_and_five_hooks(self):
        project = self.root.parent / "new"
        project.mkdir()
        profile = self.root.parent / "profile"
        source = self.package / "LICENSE"
        lf = self.license.replace(b"\r\n", b"\n")
        source.write_bytes(lf.replace(b"\n", b"\r\n"))
        with patch.dict(os.environ, CODEX_FLOW_HOME=str(profile), CODEX_HOME=str(profile)):
            install.install(project)
            inner = project / "codex-flow" / "LICENSE"
            self.assertEqual(inner.read_bytes(), source.read_bytes())
            self.assertEqual(install.install(project), [])
            source.write_bytes(lf)
            self.assertEqual(install.install(project), [])
            self.assertEqual(inner.read_bytes(), lf.replace(b"\n", b"\r\n"))
        self.assertFalse(profile.exists())
        self.assertEqual(set(install.V3C), set(install.V3B).union(V3C_FILES))
        self.assertEqual(set(install.V3C11), set(install.V3C).union(NEW_FILES, ["LICENSE"]))
        self.assertEqual(set(install.V3C2), set(install.V3C11).union(I18N_FILES))
        expected = {project / "codex-flow" / name for name in (*install.V3C2, *install.V3D_FILES)}
        hooks = project / ".codex" / "hooks.json"
        self.assertEqual({p for p in project.rglob("*") if p.is_file()},
                         expected | {project / "AGENTS.md", hooks})
        config = json.loads(hooks.read_bytes())
        self.assertEqual(set(config), {"hooks"})
        self.assertEqual(list(config["hooks"]),
                         ["SessionStart", "UserPromptSubmit", "Stop", "PostToolUse", "PreToolUse"])
        for event, groups in config["hooks"].items():
            group = dict(hooks=[dict(type="command", command=install.hook_command(project),
                                     statusMessage=f"codex-flow {event}", timeout=30)])
            if event in ("PostToolUse", "PreToolUse"):
                group["matcher"] = "^(Bash|Write|Edit|apply_patch)$"
            self.assertEqual(groups, [group])

    def test_3c1_upgrade_adds_inner_license_and_preserves_project_license(self):
        # Check the released fingerprints before substituting small CRLF fixtures.
        self.assertEqual(install.V3C1, {
            "install.py": "8e8a3671cda0fe0078c6f3aa930a512fe07906b375082f181aca643c81f2fb4d",
            "README.md": "3bbe0e76b979ca2a19780551da51c21cb0508086b526ad25b1f44170c5de4f1f",
            "test_upgrade.py": "6854b4fe74ba95fcc1589b8c6041920cc6b1c6d1163129ca9eafa31fbe5e65a1",
        })
        root_license = self.root / "LICENSE"
        root_license.write_bytes(b"Project terms\r\n")
        self.guide.write_bytes(self.block(b"new text"))
        previous = {name: ("3C.1 " + name + "\n").encode() for name in install.V3C1}
        for name in (*install.V3C, *NEW_FILES):
            data = previous.get(name, (self.package / name).read_bytes())
            (self.target / name).write_bytes(data.replace(b"\n", b"\r\n"))
        with patch.dict(install.V3C1, {name: fingerprint(data) for name, data in previous.items()}):
            changes = install.install(self.root)
        self.assertEqual(set(changes), {self.target / name for name in (*previous, "LICENSE", *I18N_FILES, *install.V3D_FILES)})
        self.assertEqual(changes[0], self.target / "LICENSE")
        self.assertEqual(install.install(self.root), [])
        self.assertEqual((self.target / "LICENSE").read_bytes(), self.license)
        self.assertEqual(root_license.read_bytes(), b"Project terms\r\n")

    def assert_license_conflict_is_read_only(self):
        def snapshot():
            return {p: p.read_bytes() if p.is_file() else None for p in self.root.rglob("*")}

        before = snapshot()
        with self.assertRaisesRegex(ValueError, "LICENSE"):
            install.install(self.root)
        self.assertEqual(snapshot(), before)

    def test_preflight_preserves_different_inner_license(self):
        (self.target / "LICENSE").write_bytes(b"Local license\n")
        self.assert_license_conflict_is_read_only()

    def test_preflight_rejects_missing_or_modified_package_license(self):
        (self.root / "LICENSE").write_bytes(self.license)
        source = self.package / "LICENSE"
        source.unlink()
        self.assert_license_conflict_is_read_only()
        source.write_bytes(self.license + b"Additional terms\n")
        self.assert_license_conflict_is_read_only()

    def test_upgrade_preserves_tasks_trust_definition_and_custom_rules(self):
        (self.target / ".gitignore").write_bytes(b".local/\r\n__pycache__/\r\n*.pyc\r\n")
        (self.target / "flow.py").write_bytes(b"previous version\r\n")
        for path in (self.target / ".local" / "thread.json", self.root / "work-items" / "A" / "spec.json"):
            path.parent.mkdir(parents=True)
            path.write_bytes(b'{"keep":true}')
        before = self.hooks.read_bytes()
        changes = install.install(self.root)
        self.assertEqual(self.guide.read_bytes(), self.block(b"new text"))
        self.assertNotIn(self.hooks, changes)
        self.assertEqual(self.hooks.read_bytes(), before)
        self.assertEqual((self.target / ".local" / "thread.json").read_bytes(), b'{"keep":true}')
        self.assertEqual((self.root / "work-items" / "A" / "spec.json").read_bytes(), b'{"keep":true}')
        for name in install.FILES:
            self.assertEqual((self.target / name).read_bytes(), (self.package / name).read_bytes())
        self.assertEqual(install.install(self.root), [])

    def test_upgrade_in_place_updates_only_marked_block(self):
        for name in install.FILES:
            (self.target / name).write_bytes((self.package / name).read_bytes())
        with patch.object(install, "SOURCE", self.target):
            self.assertEqual(install.install(self.root), [self.guide])
            self.assertEqual(self.guide.read_bytes(), self.block(b"new text"))
            self.assertEqual(install.install(self.root), [])

    def test_20_and_25_add_only_both_tool_hooks_and_preserve_state(self):
        base = json.loads(self.hooks.read_bytes())
        del base["hooks"]["PostToolUse"]
        del base["hooks"]["PreToolUse"]
        for version, registry in (("2.0", install.V20), ("2.5", install.V25)):
            with self.subTest(version=version):
                guide = f"rules {version}".encode()
                previous = f"script {version}\n".encode()
                old = {"AGENTS.fragment.md": fingerprint(guide + b"\n"),
                       "flow.py": fingerprint(previous)}
                self.guide.write_bytes(self.block(guide))
                (self.target / "flow.py").write_bytes(previous)
                self.hooks.write_bytes(json.dumps(base).encode())
                with patch.dict(registry, old):
                    self.assertIn(self.hooks, install.install(self.root))
                self.assertEqual(self.guide.read_bytes(), self.block(b"new text"))
                self.assert_added_hooks(base, "PostToolUse", "PreToolUse")
                self.assertEqual(install.install(self.root), [])

    def test_3a_upgrade_preserves_four_hooks_and_lessons(self):
        self.upgrade_four_hooks(install.V3A, {"AGENTS.fragment.md": b"3A rules\n",
                                             "supervisor.py": b"3A code\n"})

    def test_3b_upgrade_preserves_four_hooks_and_lessons(self):
        self.upgrade_four_hooks(install.V3B, {"AGENTS.fragment.md": b"3B rules\n",
                                             "direction.py": b"3B code\n"})

    def test_3c_upgrade_preserves_all_hooks_and_risk_history(self):
        previous = {name: ("3C " + name + "\n").encode() for name in install.V3C}
        for name, data in previous.items():
            (self.target / name).write_bytes(data.replace(b"\n", b"\r\n"))
        self.guide.write_bytes(self.block(previous["AGENTS.fragment.md"].rstrip()))
        config = json.loads(self.hooks.read_bytes())
        config["hooks"]["PreToolUse"].insert(0, dict(
            matcher="Bash", hooks=[dict(type="command", command="echo user-hook")]))
        settings = b"\xef\xbb\xbf" + json.dumps(config, indent=4).replace("\n", "\r\n").encode()
        history = b'{"version":"3C","n":12,"level":"review","chain_hold":true}'
        keep = {
            self.hooks: settings,
            self.root / "work-items" / "A" / "sentinel.json": history,
            self.root / "work-items" / "A" / "direction.json": b'{"risks":["pending"]}',
            self.target / ".local" / "sentinel" / "local.json": history,
            self.target / ".local" / "lessons" / "keep.json": b'{"keep":true}',
        }
        for path, data in keep.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        with patch.dict(install.V3C, {name: fingerprint(data) for name, data in previous.items()}):
            changes = install.install(self.root)
        self.assertEqual(set(changes), {self.guide} | {self.target / n for n in install.FILES})
        for name in ("direction.py", "sentinel.py", "flow.py"):
            self.assertLess(changes.index(self.target / "scope.py"), changes.index(self.target / name))
        self.assertEqual(self.guide.read_bytes(), self.block(b"new text"))
        self.assertEqual(install.install(self.root), [])
        for path, data in keep.items():
            self.assertEqual(path.read_bytes(), data)

    def upgrade_four_hooks(self, registry, previous):
        self.guide.write_bytes(self.block(previous["AGENTS.fragment.md"].rstrip()))
        for name, data in previous.items():
            (self.target / name).write_bytes(data.replace(b"\n", b"\r\n"))
        lesson = self.target / ".local" / "lessons" / "keep.json"
        lesson.parent.mkdir(parents=True)
        lesson.write_bytes(b'{"keep":true}')
        before = json.loads(self.hooks.read_bytes())
        del before["hooks"]["PreToolUse"]
        before["description"] = "existing rules"
        self.hooks.write_bytes(json.dumps(before, indent=4).encode())
        with patch.dict(registry, {name: fingerprint(data) for name, data in previous.items()}):
            changes = install.install(self.root)
        self.assertEqual(self.guide.read_bytes(), self.block(b"new text"))
        self.assert_added_hooks(before, "PreToolUse")
        self.assertEqual(changes[-1], self.hooks)
        self.assertEqual(lesson.read_bytes(), b'{"keep":true}')
        for name in ("supervisor.py", "outline.py", "exploration.py", "direction.py",
                     "test_outline.py", "test_exploration.py", "test_direction.py", "GUIDE-3B.md",
                     *V3C_FILES, *NEW_FILES):
            self.assertLess(changes.index(self.target / name), changes.index(self.target / "flow.py"))
            self.assertEqual((self.target / name).read_bytes(), (self.package / name).read_bytes())
        self.assertEqual(install.install(self.root), [])

    def test_do_not_duplicate_supervision_under_different_matcher_or_name(self):
        original = self.hooks.read_bytes()
        variants = (("*", None), ("", None), (".*", None), ("^Bash$", None),
                    (install.POST_MATCHER, 'python "./codex-flow/flow.py" hook'))
        for event, (matcher, alias) in product(("PostToolUse", "PreToolUse"), variants):
            with self.subTest(event=event, matcher=matcher):
                config = json.loads(original)
                group = config["hooks"][event][0]
                group["matcher"] = matcher
                handler = group["hooks"][0]
                handler["statusMessage"] = "Another label"
                if alias:
                    handler["command"] = alias
                before = json.dumps(config).encode()
                self.hooks.write_bytes(before)
                with self.assertRaises(ValueError):
                    install.install(self.root)
                self.assertEqual(self.hooks.read_bytes(), before)
                self.assertFalse((self.target / "flow.py").exists())

    def test_preserve_unrelated_tool_hooks(self):
        external = dict(matcher=".*", hooks=[dict(type="command", command="echo user-hook")])
        original = {"hooks": {"PostToolUse": [external], "PreToolUse": [external]}}
        self.hooks.write_bytes(json.dumps(original).encode())
        install.install(self.root)
        hooks = json.loads(self.hooks.read_bytes())["hooks"]
        for event in original["hooks"]:
            groups = hooks[event]
            self.assertEqual(len(groups), 2)
            self.assertEqual(groups[0], external)
            self.assertEqual(groups[1]["matcher"], install.POST_MATCHER)
        self.assertEqual(install.install(self.root), [])

    def test_preflight_rejects_wrong_filename_or_edited_file(self):
        before = self.hooks.read_bytes()
        for name, content in (("README.md", b"previous version\n"),
                              ("README.md", b"local customization\n"),
                              ("supervisor.py", b"custom 3A code\n"),
                              ("direction.py", b"existing user module\n"),
                              ("review_worker.py", b"existing user worker\n"),
                              ("GUIDE-3C.md", b"custom instructions\n"),
                              ("sentinel.py", b"custom 3C monitor\n"),
                              *((name, b"existing user file\n") for name in (*NEW_FILES, *I18N_FILES))):
            with self.subTest(name=name):
                path = self.target / name
                path.write_bytes(content)
                with self.assertRaises(ValueError):
                    install.install(self.root)
                self.assertEqual(self.guide.read_bytes(), self.block(b"old text"))
                self.assertEqual(self.hooks.read_bytes(), before)
                self.assertFalse((self.target / "install.py").exists())
                self.assertEqual(path.read_bytes(), content)
                path.unlink()

    def test_preflight_rejects_custom_or_malformed_guidance(self):
        for content in (self.block(b"old text "), self.block(b"new text") * 2,
                        install.BEGIN.encode(), (install.END + install.BEGIN).encode()):
            self.guide.write_bytes(content)
            with self.assertRaises(ValueError):
                install.install(self.root)
            self.assertEqual(self.guide.read_bytes(), content)
            self.assertFalse((self.target / "flow.py").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
