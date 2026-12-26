# Testing Codex Compass 3D

[Home](../README.md) · [简体中文](../TESTING.md) · [Command guide](usage.md)

Three checks answer different questions. Offline tests exercise the rules, `doctor` checks the installed configuration, and a live session shows whether the client actually runs hooks.

## 1. Reproduce the offline checks

From the repository root, run the following in PowerShell with Python 3.8 or later.

```powershell
python -B -X utf8 codex-flow/demo3d.py
python -B -X utf8 codex-flow/demo.py
python -B -X utf8 codex-flow/bilingual_demo.py
python -B -X utf8 -m unittest discover -s codex-flow -p "test_*.py" -v
```

The demo uses fixed reviewer responses and a temporary project. It deliberately omits a requirement and changes numeric constraints. A case marked `blocked` can be a successful test. Check for `"all_expected": true` at the end. The full 3D suite has **198 tests** and can take several minutes. These checks run offline. Use the default `CODEX_FLOW_LANG=auto` for the test suite.

### Paired replay for 3D

Use a trusted, separate 3C.2 checkout at commit `ccf874c`. The script imports Python code from that directory. Substitute its path below.

```powershell
python -B -X utf8 codex-flow/demo3d.py --compare "D:\codex-compass-3C.2"
```

Across 13 scenarios, 3C.2 matched 26 of 50 expectations and 3D matched 50 of 50. There were 24 improvements and zero regressions in this set. Use `--case redirect` to isolate the handoff after a course correction. Cases include allowed actions, so refusing everything would fail.

The replay uses temporary projects, fixture reviews and simulated tool events. It does not launch training or deployments. Separately, `test_workspace3d.py` runs a small Python test suite through failure, repair, input invalidation and retest. These targeted cases cannot estimate long-term drift rates or verify live client event delivery.

### English and Chinese comparison

The [paired demo](../codex-flow/bilingual_demo.py) checks 28 decisions in each language. It counts 8 constraint comparisons, 3 routing decisions, 3 preflight checks, 6 delivery checks and 8 supervision checks. Each decision is compared with its own expected outcome before comparing the languages.

| Same fixtures | Chinese as expected | English as expected | Different decisions |
| --- | ---: | ---: | ---: |
| 3C.1.1 | 28/28 | 14/28 | 14 |
| 3C.2 | 28/28 | 28/28 | 0 |

To reproduce the baseline, copy only `bilingual_demo.py` into `codex-flow/` in a separate checkout of [3C.1.1](https://github.com/yukimiracle/codex-compass/tree/3C.1.1). Run it there. A nonzero exit is expected on the older version. Inspect `results` for the expected and observed decision in each case.

The trial deliberately supplies overoptimistic audit answers and checks what still fails after all keyword checks pass. It sends events directly to the hook handlers and starts harmless scripts only if allowed. It does not verify client trust, GPU execution or general language accuracy. The examples target known regressions.

A separate run used two independent extractors and separate reviewers for each language. Both reviews caught a reversed upper bound, years changed to days and a dropped prohibition. Both accepted the corrected report using 5000 ms for 5 seconds. This model-assisted run is separate from the reproducible offline counts.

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
