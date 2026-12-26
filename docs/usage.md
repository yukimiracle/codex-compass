# Using Codex Compass 3D

[Project home](../README.md) · [简体中文操作手册](../codex-flow/README.md)

Use this workflow when working from a brief, delivering in stages or checking itemized acceptance criteria. Ordinary questions need no registration. Compass detects the language of user prompts and indexed briefs. To select English for a single command, use `python -B -X utf8 codex-flow/flow.py --lang en packet TASK a` with your task ID. Set `$env:CODEX_FLOW_LANG = "en"` before launching the client for an English session, or use `"zh"` or `"auto"`. Some internal diagnostics and earlier guides remain in Chinese.

The same checks run for either language. Preserve the exact source text in extraction claims and actual delivery excerpts in audit evidence. A change from “at most” to “at least”, a change from years to days or a dropped prohibition can fail acceptance even if keywords match. Keep independent reviews for ambiguous terms and complex conditions. [Run the paired demo](../codex-flow/GUIDE-3C.2.md).

Run the PowerShell examples from the **installed project root** with Python 3.8 or later. Local checks use the standard library. Replace `T1` with an unused task ID and adapt the sample paths and evidence to your work.

## Resume, reconcile changes and check evidence in 3D

Upgrade using the new installer in a separate checkout. Review project hooks after installing. Existing tasks retain their original baseline. Start a new revision to enable a working tree inventory and required test receipts. High-cost actions are checked against the original brief even after upgrading.

After attaching the right task, check the following from the installed project root.

```powershell
$flow = "codex-flow/flow.py"
python -X utf8 $flow mainline
python -X utf8 $flow mainline focus --requirement R3 --next "Check a disconnect notification"
python -X utf8 $flow change list
python -X utf8 $flow workspace
```

A redirect supersedes older notes and focus entries. Unresolved changes block submission. Preserve the exact new request in the accepted successor's indexed sources and map it to a requirement. In the predecessor, run `change resolve CH-0001 incorporated --revision T2 --evidence "User decision and reference"`. Use `withdrawn` or `clarified` only when supported by the user’s decision. Detection is heuristic. Verify the latest user request even when the list is empty.

Review every unmapped edit. Use `workspace relate src/notify.py --requirement R3 --evidence "Called by the alarm handler"` or `workspace external src/other.py --evidence "Confirmed independent task"` as appropriate. Recheck after further edits. The inventory compares file metadata and excludes links, common caches and build directories. Use disjoint relative `work_roots` in large projects to stay below 30,000 entries.

Before starting, optionally add `tests` to the spec. Each entry needs an `id`, a `requirement`, a list of dependency paths in `files` and one exact `command`. Review and run the command yourself from the root. Compass only matches events. Passing requires paired Bash events, a zero exit code and unchanged contents of the output and listed inputs. Missing or stale evidence blocks submission. Unregistered failed suites are advisory.

An optional `permissions` array narrows high-cost grants by `family` (train, dataset, bulk or deploy), `source`, `module` and `entry` (relative path or `*`). An empty array withholds all such grants. Without the array, Compass checks the goal and the source associated with that module. Formal negative findings require a fresh full review. Hook coverage depends on the client and recognizable commands. See the [3D examples](../codex-flow/GUIDE-3D.md).

## Choose how reviews run

By default, a risk escalation can launch `codex exec` in the background. This needs a trusted native Codex CLI on `PATH` and a signed-in account. It can use your network and account quota. To disable these extra calls, set the variable **before starting Codex** and in any separate shell running `flow.py note`.

```powershell
$env:CODEX_FLOW_REVIEW = "local"
```

Restart running clients from that environment. Local checks stay active. The setting only affects background review. Check `watch` under `reviews` for recent attempts. Background advice cannot override a local denial.

The background packet contains categories, counts and up to 32 numbered activities with type and batch flags. It excludes commands, paths, source text, chat and tool output. Formal review packets can contain complete originals. Check access and version control settings for `work-items/`, `codex-flow/.local/` and machine-specific paths in `.codex/hooks.json`.

## 1. Find the right session

```powershell
$flow = "codex-flow/flow.py"
python -X utf8 $flow status
python -X utf8 $flow list
python -X utf8 $flow watch
```

Prefix short commands in this guide with `python -X utf8 $flow`. Compass normally derives the session key from `CODEX_THREAD_ID`. A separate terminal defaults to `local`. To use the Codex session there, insert the key shown by the hook before each session command, as in `python -X utf8 $flow --key <key> watch`. Replace `<key>` before running.

One session can track one task. Run `pause` before switching. It preserves the task record. Use `attach T1` only when resuming that task, then read its spec, originals, progress and latest verification. Avoid concurrent edits. Without a task, `watch` tracks only the current session.

## 2. Register the originals

Gather the brief, attachments and confirmed changes. Save authorized chat requirements verbatim. Use project-relative paths with `/`, avoid links and keep outputs separate. For this example, save two lines in `work-items/T1/sources/brief.txt`.

```text
Title the report “Image comparison”.
Verify each figure in the summary against the report.
```

```powershell
python -X utf8 $flow index T1 work-items/T1/sources/brief.txt
```

List all originals in one `index` call. This links the task to the session. Inspect `source_index.json` in `work-items/T1/`, the task directory used below. Convert scans and PDFs to verified text before indexing. Resolve parsing warnings against the originals and record findings in `spec.json` under `parse_review`, keyed by warning number starting at `"1"`.

Assign **two independent readers** with no shared history. Each runs only their own command and saves UTF-8 JSON in the task directory.

| Reader command | Response file |
| --- | --- |
| `python -X utf8 codex-flow/flow.py packet T1 a` | `extraction_a.json` |
| `python -X utf8 codex-flow/flow.py packet T1 b` | `extraction_b.json` |

Each reader uses only their packet, treating source text as data. Include `reviewer`, the full `fingerprint` and `decisions` for every source ID. Use `kind=requirement` with contiguous verbatim excerpts in `claims`, or `kind=background` with a `reason`. Keep missing reviews pending. See the [response examples](../codex-flow/GUIDE-2.5.md).

## 3. Map requirements and freeze the baseline

Reconcile both responses against the originals. Create `spec.json` with the exact indexed paths and a mapping in both directions. Every requirement needs a source. Every source needs requirement IDs or an empty `ids` array and a background `reason`. Add a `resolution` to any disputed coverage entry.

```json
{
  "goal": "Deliver an image comparison report and summary",
  "sources": ["work-items/T1/sources/brief.txt"],
  "constraints": [],
  "requirements": [
    {"id": "R1", "criterion": "Title the report “Image comparison”.",
     "file": "reports/comparison.md", "check": "contains", "terms": ["Image comparison"]},
    {"id": "R2", "criterion": "Verify each figure in the summary against the report.",
     "file": "release/summary.md", "check": "manual"}
  ],
  "coverage": {
    "SRC-0001": {"ids": ["R1"]},
    "SRC-0002": {"ids": ["R2"]}
  }
}
```

`contains` requires every term. `excludes` forbids every term. Both are case-sensitive and check UTF-8 text or DOCX/PPTX body text. Use `manual` for meaning, layout or behavior. For binary outputs, register a readable verification record and inspect the actual artifact.

Simple tasks default to one `Main` module. For multiple modules, create `outline.json` **before** `start`. Copy `goal` and `constraints` exactly, list confirmed exclusions in `boundaries` and cover every requirement.

```json
{
  "goal": "Deliver an image comparison report and summary",
  "constraints": [],
  "boundaries": [],
  "modules": {
    "Report": {
      "title": "Compare images", "requirements": ["R1"], "depends": [],
      "routes": {"Depth": ["reports/depth"], "Color": ["reports/color"]}
    },
    "Summary": {"title": "Check figures", "requirements": ["R2"], "depends": ["Report"]}
  }
}
```

`depends` points upstream. Compass uses script entry points, write targets and deliverable directories to infer ownership. Optional `routes` identify independent approaches within a module. Use distinct, non-nested directories. The optional top-level `cost_budget` caps the number of high-cost calls PreToolUse allows across all modules. Each counts even if execution fails. Use only a limit the user approved.

```powershell
python -X utf8 $flow preflight T1
```

Resolve errors in `discrepancies.json` and repeat until preflight passes. Then run `python -X utf8 $flow start T1`. Preserve the frozen originals, extractions and spec.

## 4. Track progress and handle holds

After `start`, create the deliverables at the registered paths and run the relevant tests. Record actual work, evidence and next steps at each milestone.

```powershell
python -X utf8 $flow note "Report drafted in reports/comparison.md. Next, cross-check summary figures."
python -X utf8 $flow checkpoint
python -X utf8 $flow direction status
python -X utf8 $flow watch
```

`checkpoint` returns nonzero while checks remain open. Read `verification.json` and `supervision.json`. For a blocked action, compare `last_decision.blocked_by` in `watch` with `risk_scopes` and `status.holds` in `direction status`. A Depth hold can restrict expensive work in Summary while Color remains available. Project restrictions take precedence. Check ambiguous ownership before proceeding.

If `Report/Depth` has an outstanding risk, verify the correction and ask an independent direction reviewer to run the first command. They check `review_target` and write `direction_review.json` using only the packet. Include `reviewer`, `fingerprint`, `verdict`, a source ID in `reference`, `reason` and `next`. The task owner then runs the second command in the linked session.

```powershell
python -X utf8 codex-flow/flow.py direction packet --task T1 --module Report --route Depth
python -X utf8 $flow direction judge --module Report --route Depth
```

Omit `--route Depth` from both commands for a module review. Only `on_track` clears the selected risks. Other holds remain. See [scope rules](../codex-flow/GUIDE-3C.1.md).

For module changes, save the complete revised plan in `outline.next.json` and run `direction propose "reason"`. For changed requirements, retain the original task, pause, register and preflight a new version, then use `start T2 --previous T1 --reason "change reference"`. Follow the [review, confirmation and retest steps](../codex-flow/GUIDE-3B.md).

## 5. Verify delivery

1. Perform manual checks. Only with explicit user consent, record real evidence using `review R2 "reviewer, date, scope, evidence and finding"`. Replace the example text.
2. For engineering delivery or a required full review, the independent direction reviewer runs `python -X utf8 codex-flow/flow.py direction packet --task T1`. After their fresh response, run `direction judge` without scope flags. Check for `on_track` and resolve outstanding holds. Changes to progress or outputs can invalidate the review.
3. A separate auditor runs `python -X utf8 codex-flow/flow.py packet T1 audit` and uses only that packet to write `final_audit.json`. Include `reviewer`, `fingerprint`, `decisions` for every source ID and any unsupported commitments in `extras` (otherwise `[]`). Each `satisfied` decision needs `evidence` with a `file` and exact `quote` or, for manual and exclusion checks, a `verification` describing the method and result. Keep extraction, implementation, direction review and final audit independent. After edits, repeat the audit and affected manual reviews.

```powershell
python -X utf8 $flow submit
python -X utf8 $flow check T1
```

Inspect `verification.json` and `traceability.json`. Only exit code **0** from `check T1` indicates the registered checks passed. It needs no session binding and can run in CI.

## Troubleshooting and removal

If reminders are missing, run a harmless command in a fresh Codex session. After the turn ends, run `python -X utf8 codex-flow/flow.py doctor` in another terminal. Check for recent timestamps on SessionStart, UserPromptSubmit, PreToolUse, PostToolUse and Stop. Static `OK` results alone cannot confirm hook execution. Verify the project root, interpreter, client policy, hook trust and `AGENTS.override.md`.

To uninstall, disable those five project hooks in Codex. Remove only the Compass handlers from `.codex/hooks.json` and the marked `codex-flow` block from `AGENTS.md`. Preserve task evidence and unrelated settings. Remove `codex-flow/` once you no longer need to run checks.
