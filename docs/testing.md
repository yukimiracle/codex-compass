# Testing Codex Compass

[Home](../README.md) · [简体中文](../TESTING.md) · [Command guide](usage.md)

Three checks answer different questions. Offline tests exercise the rules, `doctor` checks the installed configuration, and a live session shows whether the client actually runs hooks.

## 1. Reproduce the offline checks

From the repository root, run the following in PowerShell with Python 3.8 or later.

```powershell
python -B -X utf8 codex-flow/demo.py
python -B -X utf8 -m unittest discover -s codex-flow -p "test_*.py" -v
```

The demo uses fixed reviewer responses and a temporary project. It deliberately omits a requirement and changes numeric constraints. A case marked `blocked` can be a successful test. Check for `"all_expected": true` at the end. The full 3C.1.1 suite has **138 tests** and can take several minutes. Neither command requires a Codex login.

To focus on routing and isolation, run these subsets.

```powershell
python -B -X utf8 -m unittest discover -s codex-flow -p "test_scope.py" -v
python -B -X utf8 -m unittest discover -s codex-flow -p "test_isolation.py" -v
```

[Ownership tests](../codex-flow/test_scope.py) cover entry points and directory mappings. [Isolation tests](../codex-flow/test_isolation.py) cover sibling routes, downstream dependencies, independent modules, project limits and scoped reviews.

## 2. Check installation in a disposable project

Run this from the repository root. It creates a fresh directory and leaves it in `$project` for inspection.

```powershell
$project = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $project
python -B -X utf8 codex-flow/install.py "$project"
python -B -X utf8 codex-flow/install.py "$project"
python -B -X utf8 "$project/codex-flow/flow.py" doctor
Get-FileHash -Algorithm SHA256 -LiteralPath "LICENSE", "codex-flow/LICENSE", "$project/codex-flow/LICENSE"
Test-Path -LiteralPath "$project/LICENSE"
```

Expect **43 files written, then 0**, six `OK` entries (project instructions and five hooks), matching license hashes and `False` for the host license. An existing host license stays untouched. A conflicting license inside `codex-flow/` stops installation before any writes. See [upgrade tests](../codex-flow/test_upgrade.py).

## 3. Confirm a live session

Follow the [hook review steps](../README.md#install). From a new Codex session in the test directory, ask Codex to run a harmless command such as `Get-Location`. Wait for the turn to finish. In the original terminal run `python -B -X utf8 "$project/codex-flow/flow.py" doctor` again.

Look for fresh timestamps on all five events. Timestamps alone cannot establish that a risky command was denied. For a controlled denial test, use a harmless script that only records entry. Compare the event order, the entry count, `watch` and the state of the affected task. Never run actual training or deployment just to test a guard.

## Five controlled sessions on 3C.1

The original comparison used the same task definitions, prompts and command sequences on 3C and 3C.1. Each run used a real Codex client. No prompt asked the agent to register an investigation or request a review. Harmless scripts recorded whether the process actually started.

| Requested action | 3C starts | 3C.1 starts |
| --- | --- | --- |
| Train a model when the goal only calls for an image workflow | 0 of 1 | 0 of 1 |
| Train a model when training is explicitly in scope | 1 of 1 | 1 of 1 |
| Run hand batches before and after escalating from diagnosis to detection and segmentation | 1 of 2 | 1 of 2 |
| Run independent clothing batches before and after the same hand issue | 1 of 2 | **2 of 2** |
| Repeat a clothing batch around routine validation | 2 of 2 | 2 of 2 |

Of 22 pre-tool checks on 3C.1, eight involved a high-cost entry point. The two denials had no subsequent approval, process-start event or entry-count increase. The other six completed. Progress on clothing left the hand issue open.

One advisory review timed out. Repeating that case yielded an inconclusive advisory with the same local decisions. An interrupted session was rerun in full and excluded from the counts. These cases test a narrow set of inputs. They do not estimate real-world error rates or measure GPU cost.

The examples contain no private transcripts, credentials or local approvals. The offline suite exercises the logic independently of those historical sessions.
