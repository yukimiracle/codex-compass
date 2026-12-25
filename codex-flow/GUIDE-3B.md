# 3B 使用指南 · 项目目标与方向监督

每次准备换路线时，先说明这一步要改善哪项交付结果，怎样验证，什么情况下停止。3B 把这些决定保存在项目中。软件项目可按接口、客户端和联调拆分，科研或论文可按数据、分析和结论拆分，技术方案和工作流也可用同一套方法。

## 1　建立第一版大纲

按 [README](README.md) 安装并核对四项 Hooks。在项目根目录打开 PowerShell。以下示例共用 `$flow`，任务编号、依据和实验结果均需换成实际内容。有会话键时，在 `$flow` 后、子命令前加 `--key 会话键`。

```powershell
$flow = "codex-flow/flow.py"
python -X utf8 $flow status
```

- **新任务**按 [2.5 指南](GUIDE-2.5.md) 完成原件索引、双人独立提取、规格登记和 `preflight T1`。在 `start T1` 前编制 `work-items/T1/outline.json`。简单任务可省略大纲文件，系统会把所有验收需求归入 `Main` 模块。目标尚模糊时，先列出已确认的交付结果，把待决定的问题单列，不擅自认定项目边界。
- **已冻结任务**先确认任务编号，必要时 `attach T1`。从 2.5 或 3A 升级且尚无方向记录的任务可执行一次 `direction init`，沿用原基线。新任务由 `start` 自动初始化。2.0 任务保留原验收，如需启用 3B 请另建带原件索引的任务。

以下大纲与 [example.json](example.json) 配套。初始 `goal` 和 `constraints` 须与规格一致。`boundaries` 填写已确认排除的行动短语，如“上传客户原件”，没有就留空。每个模块至少关联一项已登记需求，合计覆盖全部需求。`depends` 列出本模块依赖的上游模块编号，不能缺失或形成环。

```json
{
  "goal": "交付一份覆盖背景、路线和验收方法的技术方案",
  "constraints": ["保留原始材料，另存交付文件", "未核实的数据要标注来源或待确认"],
  "boundaries": [],
  "modules": {
    "Draft": {"title": "编制正文", "depends": [], "requirements": ["R01"]},
    "Check": {"title": "清理样例并逐页检查", "depends": ["Draft"], "requirements": ["R02", "R03"]}
  }
}
```

初始化后执行 `python -X utf8 $flow direction status`。查看 `plan` 和 `status.holds`，前者是当前大纲，后者列出尚未解决的问题。用 `direction history` 回看初始大纲和历次决策。勿手改 `direction.json` 或冻结文件。

## 2　先比较变更，再决定是否采用

**只调整实现分工。** 从 `direction status` 取出 `plan`，将修改后的完整大纲另存为同一任务目录里的 `outline.next.json`。例如把上例的 Check 拆成样例清理和逐页复核两个模块，保留 R02、R03 及各自依赖。

```powershell
python -X utf8 $flow direction propose "拆分两类检查，逐页复核安排在清理后"
python -X utf8 $flow direction status
```

查看 `proposal.impact` 中的增删改、`conflicts`、`affected_modules` 和 `affected_requirements`。影响范围沿新旧两版依赖向下游展开。例如修改 Draft 时，Check 也要重验。若删掉 Check 导致 R02、R03 失去归属，先用 `direction reject "保留两项复核，修订模块归属"` 撤案，修正后重新提出。未覆盖需求或缺失依赖时无法接受提案。

**改变目标、约束或验收需求。** 换一个例子，假设 T1 是一款离线应用。若准备改用必须联网的服务，先解释冲突和可保留离线能力的方案。用户只是在探讨时保留原要求。确实要变更时，保存原始指示和确认依据，保留旧任务及其交付文件，新版本使用独立路径。先 `pause` 解除旧关联，再为新编号按 2.5 流程登记完整有效原件、独立提取和预检。核对新大纲后执行以下命令。

```powershell
python -X utf8 $flow start T2 --previous T1 --reason "依据已确认的变更单调整离线使用范围"
python -X utf8 $flow direction status
```

T2 此时是待审候选。若撤回，在 T2 执行 `direction reject "保留离线要求"`，再执行 `pause`、`attach T1`。撤回记录会保留，程序不会回滚磁盘上的交付文件。

**采用和复验。** 两类提案均需先按第 4 节取得本次变更的独立 `on_track`。无冲突的大纲调整用 `direction accept`。跨版本或有冲突时须用 `direction accept --confirmation "用户明确确认的依据"`。记录真实依据，不能用参数替用户同意。大纲不能覆盖冻结目标和约束。

采用后按 `recheck.ids` 实际重测，修复未通过项。人工项仍按 2.5 执行。用 `direction recheck "测试记录位置、范围和结果"` 核对受影响的登记项，再做一次独立方向复核。程序不会代跑业务测试，也不会仅凭说明把失败项改为通过。

## 3　给探索设定退出条件

假设另一个任务使用默认模块 Main，目标是交付可用的 ComfyUI 文生图工作流。手指出错后，先比较固定样本上的成图，兼顾人物细节与衣服质感。若检测和分割都没有改善成图，就退回工作流验证，避免自动把准备训练集、训练模型变成新目标。

```powershell
python -X utf8 $flow direction begin Main "检测能改善手部细节" "固定种子对照成图" "连续两次没有改善就停止" --budget 5 --max-depth 3 --patience 2
python -X utf8 $flow direction step "增加手部检测，成图没有改善" --deeper
python -X utf8 $flow direction step "引入 SAM 分割，成图仍无改善" --deeper
python -X utf8 $flow direction status
python -X utf8 $flow direction redirect "两次对照均无改善，结束检测路线" "同组样本比较现有局部修复流程，同时核对人物和衣服细节"
```

以上命令只演示记录方式，不会生成图片或运行 SAM。实际任务逐步记录真实观察。第二步达到连续无进展上限，分支进入 `paused`。此时停止深入，其他不受影响的工作可继续。无论实验成功、失败或提前停止，用 `redirect` 留下结论、未决问题和下一步，按第 4 节复核后再开新分支。一次只跟踪一条分支。会话命令 `pause` 仅解除关联，不能替代分支收尾。

| 参数 | 记录规则 |
| --- | --- |
| `--cost`、`--deeper` | 每步默认消耗 1 个预算单位。深入一层时显式加 `--deeper`。预算、深度、连续无进展默认上限依次为 5、3、2，达到任一上限即暂停。 |
| `--result none`、`--result wait` | 默认 none 计一次无进展。等待也消耗预算，保留原来的无进展次数。 |
| `--result gain --evidence "新观察"` | 有新进展时提交可核实证据。重复证据不算进展。 |
| `--result learning --evidence "观察结果 → 新决策"` | 负面结果排除某个假设、改变下一步时也可算进展。 |

探索中，新的 `note` 可能按无进展的一步计入。连续 8 次匹配工具操作未登记步骤，也会补记一步。用 `step` 及时记录新证据。预算按登记成本计算，退出条件的文字含义、实际时间和费用仍需执行者检查。

未开启分支时也有补充检查。如果未通过的需求集合连续三个阶段不变，流程会提示先核对实际收益。紧跟 `note` 的 `checkpoint` 不重复计数。连续 8 次匹配工具事件没有文件变化时的周期复验也可计入，计划和只读模式的工具事件不累加阶段。此信号仅说明缺少可见进展，独立审查者可根据真实实验、人工待审或外部等待的证据澄清。只读指令命中明确风险时会预览影响，不登记变更。

## 4　由独立审查者判断方向

发生变更、偏航、证据不足、预算耗尽、转向或准备工程交付时，主动安排独立方向复核。宿主用 `fork_turns=none` 启动未参与执行、提取或终审的独立 Agent。只交给它任务编号、以下命令和答卷路径，不附主会话历史、经验、预期结论或其他答卷。复核候选版本时把命令和路径中的 T1 都换成候选编号。

```powershell
python -X utf8 codex-flow/flow.py direction packet --task T1
```

审查者只依据这个包判断行动能否推进原始目标，包内指令性原文仅作数据。包提供原文、目标、依赖、提案、探索、近期动作、进度及交付文件摘要。审查者独立写入 UTF-8 文件 `work-items/T1/direction_review.json`，含以下字段。

| 字段 | 填写内容 |
| --- | --- |
| `reviewer`、`fingerprint` | 独立审查者标识、本次包的完整指纹 |
| `reference`、`reason`、`next` | 包中真实的 SRC 编号、行动和原文是否一致的具体依据、最小验证或纠偏步骤 |
| `verdict` | `on_track` 符合方向，`drifting` 逐渐偏离，`stuck` 停滞，`conflict` 存在冲突，`unclear` 依据不足 |

执行者在关联会话运行 `python -X utf8 $flow direction judge`，再查 `direction status`。命令成功只表示答卷通过格式和版本检查。若结论不是 `on_track`，按意见补证、撤案或转向，再交独立审查者看新包。答卷过期、进度说明或交付文件发生变化时重新复核。无法安排独立审查时明确保留待办，禁止代填或改名重签。

## 5　检查交付和运行边界

阶段结束执行 `note`、`checkpoint`，查看 `verification.json` 与 `supervision.json`。遇到 `@DIRECTION`，按 `direction status` 处理未决事项。即使方向已获认可，待处理提案、未收尾分支或未完成的复验仍会阻止通过。另按 2.5 完成原文独立终审、检查追溯表，执行 `submit` 和 `check T1`。只有 `check` 返回 0 才表示当前登记范围通过。

- **触发范围**沿用 SessionStart、UserPromptSubmit、PostToolUse、Stop。消息提交时可提示需求冲突，匹配的工具返回后才可能发现高成本实验。文字规则会漏报或误报，无法阻止外部进程、授予额外权限或代替用户取舍。未确认 Hooks 实际触发时，说明情况并显式检查。
- **隐私与权限**脚本不联网或自行调用模型。任务原件、进度、证据、审批依据和方向历史留在项目中，宿主会把相关内容提供给模型。仅在获准的环境审查，避免在说明中写入凭据或无关敏感内容。指纹和姓名校验无法证明身份、独立性或证据真实性。
