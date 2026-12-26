# Modified for Codex Compass 3D. Upgrade unmodified 3C.2 payloads.
"""Install a project-local Codex Flow copy. Never grant trust or run hooks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import stat
import sys
import tempfile

SOURCE = Path(__file__).resolve().parent
# Install the license before any new code. The host project's LICENSE is out of scope.
LICENSE_SHA256 = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
FILES = ("LICENSE", "i18n.py", "bilingual_demo.py", "test_i18n.py", "GUIDE-3C.2.md",
         "install.py", "flow.py", "verify.py", "AGENTS.fragment.md",
         "README.md", "example.json", "test_flow.py", ".gitignore",
         "source_parser.py", "constraint_check.py", "traceability.py",
         "test_sources.py", "test_constraints.py", "test_trace.py",
         "test_upgrade.py", "GUIDE-2.5.md", "demo.py",
         "routing.py", "lessons.py", "supervisor.py", "test_stage3.py", "GUIDE-3A.md",
         "outline.py", "exploration.py", "direction.py", "test_outline.py",
         "test_exploration.py", "test_direction.py", "GUIDE-3B.md",
         "activity.py", "sentinel.py", "review_worker.py", "test_activity.py",
         "test_sentinel.py", "test_worker.py", "GUIDE-3C.md",
         "scope.py", "test_scope.py", "test_isolation.py", "GUIDE-3C.1.md")
V3D_FILES = ("workspace3d.py", "permissions.py", "mainline.py", "test_evidence3d.py",
             "test_mainline3d.py", "test_workspace3d.py", "test_runtime3d.py", "demo3d.py",
             "GUIDE-3D.md")
FILES += V3D_FILES
TOOL_EVENTS = ("PostToolUse", "PreToolUse")
EVENTS = ("SessionStart", "UserPromptSubmit", "Stop") + TOOL_EVENTS
POST_MATCHER = "^(Bash|Write|Edit|apply_patch)$"
BEGIN, END = "<!-- codex-flow:start -->", "<!-- codex-flow:end -->"

# SHA-256 of released templates, by exact filename. Only CRLF is normalized.
V20 = {
    "install.py": "10640bc4433694c4ddc575719c5fe1ad766fe1a5a0a4246231e518e96e3905b6",
    "flow.py": "908a05a1c56aefe4a4330d11970786648dd0723386b9051533656689d6c084be",
    "verify.py": "72c318ae3ff3a07cffd57fb3538f622a697508d5a4c31cb5ffb4ac997a07038a",
    "AGENTS.fragment.md": "7cbaa48bd8204a971bbc9f5bb656f0e7c27ea6b431322b58b1331fa91607dbf6",
    "README.md": "76a868e42838f061c3d2753e5873a43fccb08c42198d2a9a56fd70f29b8dd412",
    "example.json": "f63d01c784d48a9634fc8410c2e5c29851c1e47180970692cf6f0fc35c07c883",
    "test_flow.py": "02b00c3daf99fa3a8581193e2ebebc5196f0b05ec4a39437714612ce8416b120",
    ".gitignore": "d8974a1bd0952e55874013d796a654bfe6278147b832cc19879b3c5338ea85a3",
}


V25 = {
    "install.py": "cf407af5a12fc73cae0b7e5f17c908a1c0dd180c998151728bd6c36af31a3d20",
    "flow.py": "ac74b69dd97e442a0e76a1b4fbe914b841f6f16122b130f680770efd8ff59a71",
    "verify.py": "7fe2345d14909adfa1fc82d040b2c362570a5b92cad21dcd639ac6a9026f20c5",
    "AGENTS.fragment.md": "e3e884c3b1962443a90965691f645b197b146510baf645846cfac7b5168108a4",
    "README.md": "0889af711b56e06920d63228d616d38dcd8d05feb0ee2c9e02f1064924496eb5",
    "example.json": "b841dcfd0ad07dae0ca6c0a53c73d84a61039a1580f0954589376aa6a58f98d4",
    "test_flow.py": "6d6ba1d9bf38ddab9167cd2ff5cfbc130a92db272ca0986b81748020d50233e2",
    ".gitignore": "d8974a1bd0952e55874013d796a654bfe6278147b832cc19879b3c5338ea85a3",
    "source_parser.py": "b7c3bc6bc520aeda739aeb2433e5f799bd5815ba561a0aa6cc16efe349425d7e",
    "constraint_check.py": "480512420ad246ce4fb2f64d47e384905b153ff50d586a50fc0749d211406931",
    "traceability.py": "7b851de30bf9090b7ca1bb7d7efd482489875a6bdca3360c19e27f13d39541dd",
    "test_sources.py": "191be928e3d92cc7ec0aea6ba37569b74c9fee1adb591ec6b82d32ca67281d61",
    "test_constraints.py": "c1a923d1fb93944b851adbb49ea4e32444fcd10e504b8265d464f8bc1275d095",
    "test_trace.py": "9566d3a9afd027fc8a4c44952d2e65e4046f47bce74ca1947a3b0383b10e1b89",
    "test_upgrade.py": "67ffb9f8726af5f122bba72b1c5be69e7e55882adbda3533e5bdf025fbf69afa",
    "GUIDE-2.5.md": "1933a8ad6198f48a79858f536b9f125cb4b53eca3eeffab8b56087b13d4e57cf",
    "demo.py": "e9f31219d1e112c732f92bee3cdfbe8aa03a6688b6108a3721b31ed2f37b5ddf",
}


V3A = {
    "install.py": "1e850f14c0f74295d5fceecc22e11d5a10f7a1b58f9f6d6a7d01838ff4672152",
    "flow.py": "b66aaea6c0968feedd63b7fe66bfa143b22f44dad336ae57c6eff7d487c69df8",
    "verify.py": "7fe2345d14909adfa1fc82d040b2c362570a5b92cad21dcd639ac6a9026f20c5",
    "AGENTS.fragment.md": "4af546489ee2f52eab7fcaae84ece58ef31a9bc67b60d699a6ee413533961cc9",
    "README.md": "e624e05c3012b65abdd6abca6c842e0e384f395083f1e1253ce189f4a7188a12",
    "example.json": "b841dcfd0ad07dae0ca6c0a53c73d84a61039a1580f0954589376aa6a58f98d4",
    "test_flow.py": "97690e7c3f93c92e546954fc07e226e3ece1b9be5377330e9acb93b1edea7869",
    ".gitignore": "d8974a1bd0952e55874013d796a654bfe6278147b832cc19879b3c5338ea85a3",
    "source_parser.py": "b7c3bc6bc520aeda739aeb2433e5f799bd5815ba561a0aa6cc16efe349425d7e",
    "constraint_check.py": "d16863728235bd4853dbb9576d042e684b4906d0809ad7840b3207b2813da2b6",
    "traceability.py": "7b851de30bf9090b7ca1bb7d7efd482489875a6bdca3360c19e27f13d39541dd",
    "test_sources.py": "191be928e3d92cc7ec0aea6ba37569b74c9fee1adb591ec6b82d32ca67281d61",
    "test_constraints.py": "1bcb776e30ab8b7cbaab4bd90af5101ccfa0fa7910303d9c151fcfb118da09f1",
    "test_trace.py": "9566d3a9afd027fc8a4c44952d2e65e4046f47bce74ca1947a3b0383b10e1b89",
    "test_upgrade.py": "602cdff2eb50a0160e09f9867c35804c3e722eb7baf17bf7024fe6e37069736c",
    "GUIDE-2.5.md": "1933a8ad6198f48a79858f536b9f125cb4b53eca3eeffab8b56087b13d4e57cf",
    "demo.py": "af2ed9570e2e665a9365d67d32a63fdab7dd3fae3c799e200645be40246fdac6",
    "routing.py": "7d39aae4e0c6f4cdef3213315ae9b80a4ec94287fcd808c2e83f32006f29c299",
    "lessons.py": "69dfbe4d16cadab2a7629a6f11e3387ec07c9089840d71f4d17168e519b6ee70",
    "supervisor.py": "8d88c6de14ff2c675959800dfea2936acb7ea66b16fe2e5ba46ce1864a196a5b",
    "test_stage3.py": "f8249643d8cfef7f92c0bb3a9682029710bc4d6a1bec3b6bf44d4d5ef407e984",
    "GUIDE-3A.md": "92f5ab12cb9ef595ead10cea44f05de19ee0f35071358f1815beec2bf32b78e7",
}


V3B = {
    **V3A,
    "install.py": "cf91cceee30e90a4fdca3d3291167a9cfa8d4e3a794197d589d421bf24e64205",
    "flow.py": "1ac1d28786de7b0ee600cc146477ff8e5bed8778a7d4dd6823b831c2be1c4404",
    "verify.py": "ffb71093ef7a854a57450153f440284a0642fceabbc89e4d4347f13c0b18816d",
    "AGENTS.fragment.md": "0762be9d8b7cabffa52b8cc04e23fd5d0414f5673f558617313e2a13b469b862",
    "README.md": "c908d42bd95eaf5294a999b89298d0bcc5c283d2609a28ec3c8a85965e5b792d",
    "test_upgrade.py": "f627d55b4370771a5488c6bffe3744af1df5e5b5a9d075b60060d55c48d1e752",
    "supervisor.py": "11a98f4f14c1a6dde82f59e38469c0cfbb3ea4e766c89d97a9d4d8e2e28d8c0b",
    "outline.py": "220ee47393e3b5d13c81a8c72d864a3824ac8ec3ec57c817dfb6dc6a3e1c42c2",
    "exploration.py": "11208d40dbf7542c2d9b5e7d5768776dd8f1a135716d7d041f09dcd2e61a72b9",
    "direction.py": "4434965a763a40b69d9c4867d193bc9ac68e5e50f7c93b1e5989dbfbbac6088c",
    "test_outline.py": "d01871bcaef0f76cf4ed0c3a60e829bb2dd276a2bffdbf203ddefde421318828",
    "test_exploration.py": "0909cc32490862e281bf83148cde875f33d5a0601dd02c5f049e15c2dc6f5567",
    "test_direction.py": "1b6d35d37f8f64596c4ba0e9c1b39f9ff1f4b88b50ae36b2a2198e0035622cd9",
    "GUIDE-3B.md": "a0af2e139f0cb6107d7946d50dfeb487e5ba242b0917fc3516f6cd98f231efd1",
}


V3C = {
    **V3B,
    "install.py": "bfa12b199bc146aead27bf982b7b0567808e741bfa632a9ee167ce34f1d35597",
    "flow.py": "2d75619b64f3c05b7fd197d62a7436a14aca8087ca27dc7f1307a545b4c178e0",
    "AGENTS.fragment.md": "587a2e5b5aa621eb9bd10f610b9e94532c60e73b04523cb807c8963753986e87",
    "README.md": "65404c8b5a3b84190f5339bfe7717002ad5e3cc88932dae321ac71955a3444cb",
    "test_upgrade.py": "3d1412b90f8d04e0117fe23276ca1367d1d129f90e904985243172d8b6253c5e",
    "demo.py": "d8b8f9854db65f0655694792ec9119c9383ea9c4993336c2af80013a0c08768a",
    "direction.py": "3d855d07f1f3d5877a7534ffc75b926df48630bf19c6ec169d2463f00c85c85b",
    "activity.py": "8f9174f236f42daf740656171faceee77924cd99253d3bf657ea2a163ecf2898",
    "sentinel.py": "777d98bb910ee8b9fd9840fd3e29233dc15bcfb4e3476b442ac9d25a48fd42cf",
    "review_worker.py": "59581f744f3181d2b9d2daa274ff5992d2dc9be4ed1e4c69855a2e22216b3f61",
    "test_activity.py": "d87b61d0b5c076c5aa6d73bc4ae1aa393fd933a5bba00af228b3ee0913e65bd8",
    "test_sentinel.py": "2926f3e5e9e0bd44defe4eb0be8d9afc1b8236d1dc84aa425ece1bfd2ece609f",
    "test_worker.py": "02c9540ad7a4f0a427330f9971ae863ada558ae4ebbaf52c897d02f313b3c78e",
    "GUIDE-3C.md": "2106c40513c42b1b7ecf1a2cc7379ea99cd42ebb8313b096b94f78ac9015d423",
}


# Only these payload files changed since the original 3C.1 release.
V3C1 = {
    "install.py": "8e8a3671cda0fe0078c6f3aa930a512fe07906b375082f181aca643c81f2fb4d",
    "README.md": "3bbe0e76b979ca2a19780551da51c21cb0508086b526ad25b1f44170c5de4f1f",
    "test_upgrade.py": "6854b4fe74ba95fcc1589b8c6041920cc6b1c6d1163129ca9eafa31fbe5e65a1",
}


# Unchanged files inherit the checksums of 3C.
V3C11 = {**V3C, **{
    "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "install.py": "28f41e6489e6dd6fceb64da70fd84e0b35da6c625499dfc218d8fcf4c9ef24a5",
    "flow.py": "76bcdb3500e7245f0949b0c28402fc16f26d3adcbd0592bbf21aec6394143754",
    "AGENTS.fragment.md": "ad3559b3f786bf61a66e20ec8025d2291e0b3ef5492d290bcb26a987a6093480",
    "README.md": "e577a9e9f2ecf61ec231e0705daddd04068c692b95de57bc306d8b81d8bfe402",
    "test_upgrade.py": "1b64bbe09fbaf20209dc8bf6f7ec2c5805ea7a21c370a7792c60a09715551730",
    "outline.py": "4f31f085c9c15667fa64d001459fbb8b578b4fffac00e372e2dd5966e720bd50",
    "direction.py": "b4680b8cf84fd6c0572c2f5bcb07e46f17797e074284ac2aea0807953b3a6e8b",
    "activity.py": "be8642b643fb5a4b6d536eb4ab61887e01ba3f5e0f3d8d080935c2fc35bcae25",
    "sentinel.py": "4be440f2b609611b7daf5fc6bb2b25e2b5ce340d4492986f8f02e146ffc4eb8b",
    "review_worker.py": "f6dcceffb0de508a9b25557f7f588e60331d5f651a0656902195212d3ca28938",
    "scope.py": "ced39fa4de5bf4a460fd2cd5e3bdd03e3af082a9f594f3e6a800aff4f19eddcc",
    "test_scope.py": "58a4561f7458f6034510509e3520ca73307dffcac9179e6d517dad2cceb82802",
    "test_isolation.py": "33edad8263a1f43eb91c0837d0cc9f89b4f2a2d4229699e80f6cbdf16e0ee689",
    "GUIDE-3C.1.md": "4485ddb73d6cb18a2b07862bce0a3f39d5de1e49894bc4c307d6d8feefa8f592"
}}


V3C2 = {
    "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "i18n.py": "b6acd532a0c7ddae7334e9f239d9978b2aea9fbf61392a3f92acf1714c1e6d99",
    "bilingual_demo.py": "6a324c67ef61774e63e8a24bb25c2d3fb627da790a496c30093e08d12e3e6c2e",
    "test_i18n.py": "f9e5f6eb57acfc36bea70ca5810912f66f90fa4d48c73fe66a57222a69ed5bc2",
    "GUIDE-3C.2.md": "632ba74382fd4174a76d181d5b7466f72433281a58dc12ecc22846d216a75d9b",
    "install.py": "df5b065740f9eeada8ea10904184837031f50812626940db1d63420e424fdd16",
    "flow.py": "ed0eb56ae120dafe0874a94ae6f2b4e5872f5626f5d7e16981ebdbe15cbc9dea",
    "verify.py": "d4813ed19f6f5cbbc28b8e0f99ef42fb27b3c8e8802b16e5b23a0320198beb2e",
    "AGENTS.fragment.md": "d364ce6966dab6356a805e248aa0ccbe76a4022560d8f7070f109c3bdd553f58",
    "README.md": "523e8a9d15ba5bf8c5ed0f9fb5c87e2f18e9f597b6f1fa353a7f91bbd398dd73",
    "example.json": "b841dcfd0ad07dae0ca6c0a53c73d84a61039a1580f0954589376aa6a58f98d4",
    "test_flow.py": "97690e7c3f93c92e546954fc07e226e3ece1b9be5377330e9acb93b1edea7869",
    ".gitignore": "d8974a1bd0952e55874013d796a654bfe6278147b832cc19879b3c5338ea85a3",
    "source_parser.py": "b7c3bc6bc520aeda739aeb2433e5f799bd5815ba561a0aa6cc16efe349425d7e",
    "constraint_check.py": "0652896aad69d238d55be726b98d63a6259af5d03a4d863f1e3f9ec321f0c917",
    "traceability.py": "ab7333ed93cee136facb84291e11a7b90014264c0faa15d101ef058a06f6b452",
    "test_sources.py": "191be928e3d92cc7ec0aea6ba37569b74c9fee1adb591ec6b82d32ca67281d61",
    "test_constraints.py": "4b8d0aec05674e4f5605b0cf5da05c926b6e0e958e99aa5c85ac3dd6ebebbd28",
    "test_trace.py": "9566d3a9afd027fc8a4c44952d2e65e4046f47bce74ca1947a3b0383b10e1b89",
    "test_upgrade.py": "fff5eb00b75977b73d032f75c68bd1919a5fbd9c4c47135ad808135474e745ce",
    "GUIDE-2.5.md": "1933a8ad6198f48a79858f536b9f125cb4b53eca3eeffab8b56087b13d4e57cf",
    "demo.py": "d8b8f9854db65f0655694792ec9119c9383ea9c4993336c2af80013a0c08768a",
    "routing.py": "4d0d963a51a48585e555e29c674c1b082c725303504c7b83fa8ed6b9cf76e46c",
    "lessons.py": "69dfbe4d16cadab2a7629a6f11e3387ec07c9089840d71f4d17168e519b6ee70",
    "supervisor.py": "8ba6f513d3350686496d7f1a9b9f095022b283b29dafde9e88531bfc489a7600",
    "test_stage3.py": "727975c948b6270f9750407b4931de6b44d6f93adf6be7e15bdb72fba3c98dd8",
    "GUIDE-3A.md": "92f5ab12cb9ef595ead10cea44f05de19ee0f35071358f1815beec2bf32b78e7",
    "outline.py": "b9feb6632fc2118f9e85523b369c767770289fedb235b6840817663ceac0ad20",
    "exploration.py": "538d8619c58ddcb836d5918e3586e4ea041e554b0d2885c7a03642040d49da2f",
    "direction.py": "fe42a10cd9a23463c79abbe47b286aead6ae34009e82b20d8b36732abff7dabc",
    "test_outline.py": "3ac818fc826b7e6f96e6cd3c6f8ffa7e6eecf5ea3b251272736ffdb1276c7d5a",
    "test_exploration.py": "42ca7a8e73dbcf3a6ce7b416cd2501e5578a743410c36f8146c1370d005503e6",
    "test_direction.py": "1b6d35d37f8f64596c4ba0e9c1b39f9ff1f4b88b50ae36b2a2198e0035622cd9",
    "GUIDE-3B.md": "a0af2e139f0cb6107d7946d50dfeb487e5ba242b0917fc3516f6cd98f231efd1",
    "activity.py": "b00f74c3fcdc81ff3f76f56c867ee0c340051fd5f800f40d6e888d08b9736457",
    "sentinel.py": "5e180fbfcca65dcd6add22f5cbc57fb000f385d78eee45d52313f7243c186129",
    "review_worker.py": "66be34017b1af688d0c13ce0f14c43d31941f6650c1f40c711867c9d44bcd928",
    "test_activity.py": "955a02522e6b4e77d61809de308f9ffb5b1b64988c9159fdf3f7c6926484077e",
    "test_sentinel.py": "c6f4026e721ef2915ab1ed2373d4ef5eb5ed15ee019b517c7352edff99ddb190",
    "test_worker.py": "02c9540ad7a4f0a427330f9971ae863ada558ae4ebbaf52c897d02f313b3c78e",
    "GUIDE-3C.md": "2106c40513c42b1b7ecf1a2cc7379ea99cd42ebb8313b096b94f78ac9015d423",
    "scope.py": "ced39fa4de5bf4a460fd2cd5e3bdd03e3af082a9f594f3e6a800aff4f19eddcc",
    "test_scope.py": "58a4561f7458f6034510509e3520ca73307dffcac9179e6d517dad2cceb82802",
    "test_isolation.py": "33edad8263a1f43eb91c0837d0cc9f89b4f2a2d4229699e80f6cbdf16e0ee689",
    "GUIDE-3C.1.md": "4485ddb73d6cb18a2b07862bce0a3f39d5de1e49894bc4c307d6d8feefa8f592"
}


def _is_release_file(name, data):
    checksum = hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()
    return any(checksum == release.get(name) for release in (V20, V25, V3A, V3B, V3C, V3C1, V3C11, V3C2))


def hook_command(root):
    """Quote for both Windows shells, or for a POSIX shell elsewhere."""
    exe = str(Path(sys.executable).absolute())
    script = str(Path(root).resolve() / "codex-flow" / "flow.py")
    if os.name != "nt":
        return f"{shlex.quote(exe)} -I -X utf8 {shlex.quote(script)} hook"
    # Avoid expansion in cmd.exe or PowerShell, including smart-quote delimiters.
    if any(c in exe + script for c in '"%!`$“”„‟‘’‚‛\r\n'):
        raise ValueError("Windows 路径包含无法安全传给钩子的特殊字符")
    if re.fullmatch(r"[\w.\\:\-]+", exe):
        return f'{exe} -I -X utf8 "{script}" hook'
    exe, script = exe.replace("'", "''"), script.replace("'", "''")
    return f'''powershell.exe -NoProfile -NonInteractive -Command "& '{exe}' -I -X utf8 '{script}' hook"'''


def _check(path, directory=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if (stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)
            or (not directory and info.st_nlink > 1)):
        raise ValueError(f"拒绝链接、重解析点或类型不符的路径 {path}")
    return True


def _read(path):
    return path.read_bytes() if _check(path) else None


def _guidance(old, fragment):
    data = old or b""
    text = data.decode("utf-8-sig").replace("\r\n", "\n")
    fragment = fragment.decode("utf-8-sig").replace("\r\n", "\n").strip()
    block = f"{BEGIN}\n{fragment}\n{END}"
    if BEGIN in text or END in text:
        if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) >= text.index(END):
            raise ValueError("AGENTS.md 中的 codex-flow 标记重复或不完整，请先核对")
        if block in text:
            return data
        # Replace only the old managed block. Retain the original BOM and all
        # surrounding bytes, even in files containing mixed line endings.
        prefix, _, rest = data.partition(BEGIN.encode())
        body, _, suffix = rest.partition(END.encode())
        newline = "\r\n" if body.startswith(b"\r\n") else "\n"
        if not body.startswith(newline.encode()) or not _is_release_file("AGENTS.fragment.md", body[len(newline):]):
            raise ValueError("AGENTS.md 已有自定义 codex-flow 规则，请先核对")
        return prefix + block.replace("\n", newline).encode("utf-8") + suffix
    newline = "\r\n" if b"\r\n" in data else "\n"
    tail = ("\n\n" if text else "") + block + "\n"
    return data + tail.replace("\n", newline).encode("utf-8")


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("hooks.json 包含重复键")
    return result


def matches_event(event, group):
    if event in TOOL_EVENTS:
        return group.get("matcher") == POST_MATCHER
    return group.get("matcher") in (None, "", "*")


def _flow_alias(command):
    # A changed interpreter, shell wrapper or renamed label may still invoke
    # the same script. Don't append another handler to such configurations.
    if not isinstance(command, str):
        return False
    normalized = command.replace("\\", "/").replace('"', "").replace("'", "")
    return bool(re.search(r"(?:^|[\s/])codex-flow/flow\.py\s+hook(?:\s|$)", normalized, re.I))


def _config(old, command):
    obj = {} if old is None else json.loads(old.decode("utf-8-sig"), object_pairs_hook=_unique)
    if not isinstance(obj, dict) or (obj and "hooks" not in obj and set(obj) != {"description"}):
        raise ValueError("hooks.json 顶层结构异常")
    hooks = obj.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("hooks.json 的 hooks 须为对象")
    found = set()
    for event, groups in hooks.items():
        if not isinstance(groups, list):
            raise ValueError(f"hooks.json 事件结构异常 {event}")
        for group in groups:
            if (not isinstance(group, dict) or not isinstance(group.get("hooks"), list)
                    or not isinstance(group.get("matcher", ""), str)):
                raise ValueError(f"hooks.json 分组结构异常 {event}")
            for handler in group["hooks"]:
                if not isinstance(handler, dict) or not isinstance(handler.get("type"), str):
                    raise ValueError(f"hooks.json 处理器结构异常 {event}")
                cmd = handler.get("command")
                if os.name == "nt":
                    cmd = handler.get("commandWindows", cmd)
                if handler["type"] == "command" and (not isinstance(cmd, str) or not cmd.strip()):
                    raise ValueError(f"hooks.json 命令结构异常 {event}")
                if event not in EVENTS:
                    continue
                if cmd == command:
                    if (event in found or not matches_event(event, group)
                            or handler["type"] != "command" or handler.get("async")):
                        raise ValueError(f"已有重复或受限的 codex-flow 钩子 {event}")
                    found.add(event)
                elif handler.get("statusMessage") == f"codex-flow {event}" or _flow_alias(cmd):
                    raise ValueError(f"已有不同路径的 codex-flow 钩子 {event}，请先核对")
    if len(found) == len(EVENTS):
        return old
    for event in EVENTS:
        if event not in found:
            handler = {"type": "command", "command": command, "timeout": 30,
                       "statusMessage": f"codex-flow {event}"}
            group = {"hooks": [handler]}
            if event in TOOL_EVENTS:
                group["matcher"] = POST_MATCHER
            hooks.setdefault(event, []).append(group)
    return (json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf-8")


def install(root):
    root = Path(root).expanduser().absolute()
    if not _check(root, directory=True):
        raise ValueError(f"项目目录不存在 {root}")
    root = root.resolve(strict=True)
    target, config = root / "codex-flow", root / ".codex"
    for folder in (target, config):
        _check(folder, directory=True)

    # Preflight all conflicts before writing. Publish the hook definition last.
    changes, template, originals = {}, {}, {}
    for name in FILES:
        source, dest = SOURCE / name, target / name
        content = _read(source)
        if content is None:
            raise ValueError(f"模板文件缺失 {source}")
        if name == "LICENSE" and hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest() != LICENSE_SHA256:
            raise ValueError(f"模板 LICENSE 与 Apache License 2.0 原文不符，请重新获取完整模板 {source}")
        template[name] = content
        if SOURCE != target:
            existing = _read(dest)
            if existing is None:
                changes[dest] = content
            elif content.replace(b"\r\n", b"\n") != existing.replace(b"\r\n", b"\n"):
                if not _is_release_file(name, existing):
                    raise ValueError(f"拒绝覆盖已有的不同文件 {dest}")
                originals[dest] = existing
                changes[dest] = content

    agents, hooks = root / "AGENTS.md", config / "hooks.json"
    old_agents, old_hooks = _read(agents), _read(hooks)
    guidance = _guidance(old_agents, template["AGENTS.fragment.md"])
    settings = _config(old_hooks, hook_command(root))
    # Existing hooks can run during upgrades. Publish the scope dependency
    # before its consumers and the hook entry point last.
    for name in ("direction.py", "sentinel.py", "flow.py"):
        entry = target / name
        if entry in changes:
            changes[entry] = changes.pop(entry)
    if guidance != old_agents:
        changes[agents] = guidance
    if settings != old_hooks:
        changes[hooks] = settings
    originals.update({agents: old_agents, hooks: old_hooks})
    for path, data in changes.items():
        path.parent.mkdir(exist_ok=True)
        _check(path.parent, directory=True)
        if originals.get(path) is None:
            with path.open("xb") as file:
                file.write(data)
            continue
        if _read(path) != originals[path]:
            raise ValueError(f"安装时目标发生变化 {path}")
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
            file.write(data)
        try:
            os.replace(file.name, path)
        finally:
            Path(file.name).unlink(missing_ok=True)
    return list(changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", help="已有项目根目录")
    try:
        changed = install(parser.parse_args().root)
    except (OSError, ValueError) as error:
        parser.exit(1, f"安装失败 {error}\n")
    print(f"写入 {len(changed)} 个文件。请核对目标项目的 Hooks，按需审查并信任，再开启新会话。")
