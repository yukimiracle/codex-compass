# 3C.1 使用指南 · 分支、模块和项目风险隔离

如果手部修复的深度估计路线没有带来收益，暂停继续堆叠检测工具。仍可在原目标和预算内尝试手部颜色校正，或对独立的服装模块做批量对照。若整个项目的高成本预算已用完，这两种批量操作都要停下。**风险等级决定应如何处理，风险范围决定会影响哪些工作。**

## 1　现有项目升级

按 [安装步骤](README.md) 从新包运行安装器，核对五项 Hook。由原版 3C 升级时沿用原来的事件定义，安装器不代设信任。执行前拒绝依赖客户端实际触发 `PreToolUse`。升级前已有的风险如果缺少归属信息，按项目范围处理。不要清空旧记录来解除限制。

在项目根目录运行下列命令。示例假设当前会话已关联任务 `T1`。在另一个终端查询时，请在子命令前加 `--key 会话键`。确认接续相同任务后才能用 `attach T1` 关联。

```powershell
$flow = "codex-flow/flow.py"
python -X utf8 $flow status
python -X utf8 $flow direction status
python -X utf8 $flow watch
```

`direction status` 中的 `plan` 是当前大纲，`risk_scopes` 给出未解决风险的归属，`status.holds` 列出妨碍正式交付的事项。换会话继续同一任务时，原记录仍然有效。未关联任务的会话缺少大纲，不能据此确定两个模块彼此独立。

排查一次拦截时，先查看 `watch` 中的以下字段。

| 字段 | 用途 |
| --- | --- |
| `last_decision` | 最近一次受检查操作的判定。检查 `module`、`route`、`allowed` 和 `reason`。因已有风险被拦时，`blocked_by` 显示风险来源，可能与当前操作所属模块不同。 |
| `holds`、`tracks` | 自动监督保留的限制和各自的活动记录。`Hands/Depth` 表示指定路线，`Hands/*` 表示只定位到模块。顶层 `level` 汇总风险等级，无法单凭它判断另一模块能否继续。 |
| `admitted`、`denied`、`reviews` | 本任务已放行的高成本次数、拒绝次数和近期后台审查。自动审查结果仅供参考。 |

## 2　怎样让系统知道脚本在哪个模块

新任务先按 [2.5 原文登记步骤](GUIDE-2.5.md) 编制 `spec.json`。把每项需求对应的交付文件写在 `requirements[].file`。在 `start T1` 前准备 `work-items/T1/outline.json`，确保 `goal` 和 `constraints` 与规格一致。以下示例假设已登记三项需求。

| 需求编号 | 交付文件 | 归属 |
| --- | --- | --- |
| R1 | `hands/result.txt` | Hands 手部修复 |
| R2 | `cloth/result.txt` | Cloth 服装纹理 |
| R3 | `compose/result.txt` | Compose 合成 |

```json
{
  "goal": "交付图像工作流，批量生成手部和服装对照样本",
  "constraints": ["保持人物和服装质量"],
  "boundaries": [],
  "cost_budget": 12,
  "modules": {
    "Hands": {
      "title": "手部修复",
      "requirements": ["R1"],
      "depends": [],
      "routes": {
        "Depth": ["hands/depth"],
        "Color": ["hands/color"]
      }
    },
    "Cloth": {
      "title": "服装纹理",
      "requirements": ["R2"],
      "depends": []
    },
    "Compose": {
      "title": "合成",
      "requirements": ["R3"],
      "depends": ["Hands", "Cloth"]
    }
  }
}
```

- **交付目录**　可识别的命令按脚本入口归属，写入操作可按目标文件归属。系统从文件所在目录向上找最近的非根交付目录，也会核对文件的直接父目录名是否与模块编号相同。归属须唯一。例如 `cloth/batch_generate.py` 与 R2 在同一目录，能关联到 Cloth。项目根的单个交付文件不能代表整个目录树。只有一个模块时，部分无法细分的活动可归到该模块。
- **分支目录**　`routes` 可省略。多条独立技术路线属于同一模块时，按真实分工登记每条路线的项目相对目录，使用 `/` 分隔。每条路线至少一个目录，各目录不能重复、彼此嵌套或与其他模块的交付归属冲突。分支是技术路线，与 Git 分支名无关。未声明路线也能自动发现隐性探索，但同模块内无法区分的高成本操作会保守受限。
- **依赖方向**　`depends` 表示本模块依赖谁。Hands 出现风险时，依赖它的 Compose 及更下游模块的高成本操作也受限。Cloth 和 Hands 共同被 Compose 使用，彼此没有依赖。两个模块共享一个正常的上游也不会因此互相限制。
- **预算**　`cost_budget` 可省略。数值 12 仅作演示，请依据用户批准的范围填写。目录标签、脚本名和预算不会自动赋予新的业务权限。

原有任务如需更改目录映射、模块依赖或预算，请从当前 `plan` 制作完整的 `outline.next.json`，按 [3B 变更流程](GUIDE-3B.md) 提交 `direction propose`，检查影响并独立复核。新增、修改或移除预算时，须在 `direction accept --confirmation` 后填写用户明确确认的依据。涉及原始需求、目标或约束的变化应保留旧基线，另建任务版本。不要修改已冻结的规格或直接重写方向记录。

## 3　一次风险会影响什么

以下三个例子分别从没有未决风险的任务开始。所有放行示例都假设操作在目标范围内、满足权限要求且预算有余量。

| 范围 | 触发示例 | 会限制的动作 | 仍可继续 |
| --- | --- | --- | --- |
| 分支 `branch` | Hands 的 Depth 路线连续从排查转向检测、分割，未见实际收益 | 继续扩大该路线的检测、分割或批处理，归属不清的同模块高成本操作，以及依赖它的下游高成本操作 | Hands 的 Color 路线、Cloth 的合理批量对照，以及原路线的小样本复验 |
| 模块 `module` | Hands 试图启动项目目标未包含的训练，且操作明确归属该模块 | 本次训练、Hands 各路线及其下游的高成本操作 | 无关的 Cloth 批量对照和普通诊断 |
| 项目 `project` | 涉及总体目标改变、触及明确全局禁令、项目预算耗尽后再申请高成本操作，或旧风险无法定位 | 跨模块的高成本操作。局部复核不能清除项目风险 | 符合用户要求的普通检查、核对依据和变更分析 |

命令中的说明文字、样本参数或输出目录不能证明脚本属于另一个模块。共享目录、脚本包装、混合命令、链接、项目外路径可能无法可靠定位。即使没有未决风险，已在目标范围内的高成本操作也须能定位到模块。若 `last_decision.reason` 为 `unknown`，先核对入口、目录和真实依赖。不要为了放行而改名、换目录或拆分重试。

检测和分割的连续升级由工具事件自动识别，无需先运行 `direction begin` 或主动派出审查者。例如在上面的大纲中，`hands/depth/` 下连续完成 `diagnose.py`、`detect.py` 和 `segment.py`，期间没有新的验收证据，可能产生分支风险。接下来运行 `hands/depth/batch_generate.py` 会被拒绝。若申请 `compose/batch_generate.py`，也会因依赖 Hands 被拒绝。此时申请 `cloth/batch_generate.py` 或 `hands/color/batch_generate.py` 仍可通过范围检查。

监督依赖可识别的活动和新增验收证据，无法判断脚本内部的所有行为或图像质量。请用相同条件对照样本，记录实际收益。其他模块有新进展不会清除原路线的限制，正式提交仍检查整项任务。

使用 `direction begin` 显式登记探索时，每项任务同时保留一条在途探索。独立模块遗留的局部风险本身不会阻止登记。探索模块执行获准的高成本操作后，会暂停该模块的进一步扩展，要求核对本次收益和探索预算。此时无需结束手部探索即可继续独立服装模块的常规工作，相关下游仍受限制。

### 三种预算各管什么

| 设置 | 限制对象 | 计量方式 |
| --- | --- | --- |
| 大纲顶层 `cost_budget` | 同一任务全部模块共享 | 非负整数，每次 `PreToolUse` 放行识别出的高成本调用占用一次。设为 0 即不留额度，省略时没有这项上限。放行后即使因客户端权限或执行错误未完成也不退回。独立签字不能重置已用次数。 |
| `direction begin ... --budget` | 显式探索 | 按登记的步骤成本消耗。暂停后按显式探索所在模块及依赖处理，另用 `direction redirect` 收尾。 |
| 后台模型审查限额 | 关联任务或单个未关联会话 | 滚动 24 小时最多尝试 3 次。用完后本地规则仍工作。可用 `CODEX_FLOW_REVIEW=local` 仅启用本地规则。 |

这些计数不会测量 GPU 时间、实际支出或外部任务数量。后台模型调用方式、时间限制、隐私与停用步骤见 [3C 指南](GUIDE-3C.md)。

## 4　只复核已纠正的部分

1. 先暂停受影响的动作，用最低必要成本复验原目标。保留真实结果，写 `note` 并执行 `checkpoint`。核对 `direction status` 和 `watch`，确定要处理的模块、路线和相关风险。
2. 安排未参与执行、原件提取或终审的独立方向审查者。只给它任务编号、对应命令和答卷路径。若仅复核 Hands 的 Depth 路线，审查者在项目根目录执行以下命令。

```powershell
python -X utf8 codex-flow/flow.py direction packet --task T1 --module Hands --route Depth
```

3. 审查者核对 `review_target` 后，按包内说明独立写入 `work-items/T1/direction_review.json`。答卷字段见 [3B 指南第 4 节](GUIDE-3B.md)。局部复核包仍可能包含完整原件和其他风险，须按项目权限处理。执行者在已关联的任务中用相同范围校验答卷。

```powershell
python -X utf8 codex-flow/flow.py direction judge --module Hands --route Depth
python -X utf8 codex-flow/flow.py direction status
python -X utf8 codex-flow/flow.py watch
```

4. 如需复核 Hands 下的全部局部风险，两条命令均保留 `--module Hands` 并去掉 `--route Depth`，重新生成包和答卷。`--route` 不能单独使用。只有有效的 `on_track` 才解除所选范围内对应的风险。其他模块、项目风险、显式探索和变更复验分别处理。包过期或范围不符时要重新独立复核。
5. **工程交付还需完整方向复核。** 独立审查者另用 `direction packet --task T1` 取得整项任务的包，执行者用不带范围参数的 `direction judge` 校验新答卷。再由另一位审查者按 [2.5 独立终审流程](GUIDE-2.5.md) 核对交付，执行 `submit` 与 `check T1`。局部通过、后台模型建议或一次 Stop 放行都不能代替最终验收。

## 5　验证安装

在目标项目根目录运行以下测试。测试使用临时项目，向 Hook 传入模拟事件，不会实际训练模型或批量生成图像。

```powershell
python -B -X utf8 -m unittest discover -s codex-flow -p "test_scope.py" -v
python -B -X utf8 -m unittest discover -s codex-flow -p "test_isolation.py" -v
```

这些测试可检查归属、隔离与依赖规则。客户端是否真实触发事件还须按 [安装与确认步骤](README.md) 在新会话检查。实际开发遇到拒绝时，用 `watch` 和 `direction status` 核对原因，无需在生产项目里故意触发风险。
