# Codex Compass 3D

**English** · [简体中文](README.zh-CN.md)

**Catch missing requirements and costly detours in long-running Codex tasks.** Compass keeps the original brief in your project, checks deliverables against it, and can stop an off-track command before it runs.

[Try the demo](#try-the-demo) · [Install](#install) · [Run a task](#run-a-task) · [Command guide](docs/usage.md) · [Apache 2.0](LICENSE)

## Resume a long-running task

Use `mainline` to recover the current phase, abandoned approach and next step. Check `change list` for new requirements and `workspace` for unmapped edits or tests that need rerunning. High-cost actions also depend on authorization in the original brief and the outcome of formal direction reviews.

[3D commands and upgrade notes](docs/usage.md) · [Compare releases](docs/testing.md) · [Offline replay](codex-flow/demo3d.py)

## What can go wrong?

You ask for a monitoring spec that covers **1,000 devices**, a **5-second** sampling interval and **5 years** of history. The draft mentions devices and sampling. All the registered keyword checks pass. The five-year requirement is gone.

Compass links each requirement in the original brief to its acceptance criteria and evidence in the final file. In the [offline demo](codex-flow/demo.py), that extra check catches the omission even when a simulated reviewer approves the draft.

It can also catch drift **during** a task. Suppose your goal is to build an image workflow. Hand repair has gone from diagnosis to detection to segmentation, with no new evidence of improvement. What should happen to the next batch?

```mermaid
flowchart LR
    A["Hand repair under review"] --> B{"Which batch?"}
    B --> C["More hand repair"]
    B --> D["Composite using hands"]
    B --> E["Independent clothing test"]
    C --> F["Hold for review"]
    D --> F
    E --> G["Allow within budget"]
    classDef hold fill:#fff1da,stroke:#a85b07,color:#6b3604
    classDef allow fill:#dcfce7,stroke:#138154,color:#105436
    class F hold
    class G allow
```

Compass can pause one approach, a whole module or the entire project. An independent batch can proceed if ownership is clear, the goal allows it and no global restriction applies. Passing the clothing test leaves the hand issue open.

In [five controlled Codex sessions](docs/testing.md), the 3C.1 rules stopped both out-of-scope or restricted requests before launch and allowed all six expected high-cost requests. The scripts recorded starts without spending GPU time.

## Try the demo

Use **Python 3.8+** and the standard library. The demo runs in a temporary project with fixed review answers. It needs no Codex login or model calls.

```powershell
git clone https://github.com/yukimiracle/codex-compass.git
Set-Location codex-compass
python -B -X utf8 codex-flow/demo.py
```

Prefer a [ZIP download](https://github.com/yukimiracle/codex-compass/archive/refs/heads/main.zip)? Extract it, open PowerShell in the folder containing `codex-flow/` and run the last command.

| Look for this JSON field | What it demonstrates |
| --- | --- |
| `cases.final_omission.original_checks_passed` = `true` | The keyword checks passed despite the omission. |
| `cases.final_omission.blocked` = `true` | The source comparison caught it. |
| `cases.stale_audit.blocked` = `true` | Editing the draft invalidated the previous review. |
| `all_expected` = `true` | All scenarios behaved as expected, including the repaired draft. |

**Try the same task in English and Chinese.** Run `python -B -X utf8 codex-flow/bilingual_demo.py`. Compass flags a change from “at most 5 seconds” to “at least 5 seconds” and accepts “≤ 5000 ms”. The demo also checks that a hold on hand repair leaves an independent clothing batch free to run.

[Language settings](codex-flow/GUIDE-3C.2.md) affect prompts and feedback. Both rule sets check the original text. Keep quotations verbatim and independently review ambiguous terms, nested conditions and translations.

## Install

For live supervision, use a Codex client that supports [project hooks](https://learn.chatgpt.com/docs/hooks). The commands below use PowerShell on Windows. Back up any existing `AGENTS.md` and `.codex/hooks.json` in your target project.

**Choose how reviews run first.** By default, elevated risk can trigger a separate `codex exec` review using your login and quota. It sends an activity summary, including categories and counts. For local checks only, run the following in the environment that launches Codex and the Compass commands. Restart any running client from that environment.

```powershell
$env:CODEX_FLOW_REVIEW = "local"
```

This setting disables Compass background model calls. Formal independent reviews still require separate reviewers.

1. **Install or upgrade from the cloned or extracted folder.** Replace the example path with an existing project directory.

   ```powershell
   $project = "D:\Projects\example"
   python -B -X utf8 codex-flow/install.py "$project"
   Set-Location "$project"
   python -B -X utf8 codex-flow/flow.py doctor
   ```

   The installer copies `codex-flow/` and merges the two configuration files. It preserves the project's own `LICENSE`. Repeating the install with the same configuration should write zero files.

2. **Review the five hooks.** Inspect their scripts and paths in Codex. In the CLI, use `/hooks`. Trust only definitions you have checked. The installer cannot grant trust.

3. **Verify a live session.** Open the target directory in a new Codex session. Ask it to run `Get-Location`. After the turn ends, run `doctor` again from the target directory and look for fresh event times. Configuration marked `OK` alone cannot confirm that hooks ran.

## Run a task

Start with a concrete brief in the target project's Codex session. Try this prompt.

> Create a monitoring spec in `docs/monitoring.md`. Support ≥ 1000 devices, keep the sampling interval ≤ 5 seconds, and retain history for ≥ 5 years. Register this as task MON1. Before drafting, show me where each requirement will be verified.

Check that Compass has registered `MON1` and preserved the original request under `work-items/MON1/`. If registration is incomplete, follow the [task walkthrough](docs/usage.md) before relying on project-level checks.

| When | What to do |
| --- | --- |
| During work | Ask Codex to run `python -B -X utf8 codex-flow/flow.py watch`. Inspect `holds` and `last_decision` before retrying anything. |
| In a new session | Ask Codex to check `flow.py status` and `flow.py list`. To resume that task, use `python -B -X utf8 codex-flow/flow.py attach MON1`. |
| Before delivery | From the target root, run `python -B -X utf8 codex-flow/flow.py check MON1`. A nonzero exit means the task has not passed. Check missing evidence and reviews. |

An external terminal normally has its own session key. Use `--key <session-key>` before a session-specific subcommand to inspect the same session. The task ID alone is enough for `check`.

**When the brief changes**, keep the old baseline. Review which modules depend on the change and repeat their checks. A change to the original requirements gets a new task version. See [change handling](docs/usage.md#4-track-progress-and-handle-holds).

## How it works

| Stage | What Compass does |
| --- | --- |
| **Remember** · `SessionStart` | Reads the linked task from disk and restores a short summary of its goal, constraints and pending checks. |
| **Plan** · `UserPromptSubmit` | Suggests a task level, recalls approved lessons and flags possible scope changes. For strict tasks, project instructions call for two independent readings of the brief. |
| **Decide** · `PreToolUse` | Checks recognizable commands against the approved goal, [module dependencies](codex-flow/scope.py), route restrictions and any shared budget. Local rules can deny a request before execution. |
| **Observe** · `PostToolUse` | Tracks activity and verified progress [by route](codex-flow/sentinel.py). Repeated escalation can trigger review even if the agent never declared an experiment. |
| **Verify** · `Stop` | Rechecks the task and can prompt a correction. Formal acceptance separately [checks the original sources](codex-flow/traceability.py), current files and review evidence. |

Hooks see only matching tool calls. Wrapper scripts can hide intent, and a filename can be misleading. Unknown ownership can block a costly action. Keep independent controls for spending, permissions and deployments.

**Before sharing a project**, check its ignore rules and inspect `work-items/`, `codex-flow/.local/` and `.codex/hooks.json` for original briefs, review evidence and machine-specific paths.

## Explore further

- [English command guide](docs/usage.md) · [中文操作手册](codex-flow/README.md)
- [Tests and five live-session comparisons](docs/testing.md) · [Report a reproducible issue](https://github.com/yukimiracle/codex-compass/issues) using a minimal example without private logs
- [Previous version 3C.2](https://github.com/yukimiracle/codex-compass/tree/3C.2) · [Apache License 2.0](LICENSE) · [License included with installations](codex-flow/LICENSE)

When redistributing Compass, include the license, retain applicable notices and mark modified files as required by [Section 4](https://www.apache.org/licenses/LICENSE-2.0#redistribution).

Codex Compass is an independent project unaffiliated with OpenAI.
