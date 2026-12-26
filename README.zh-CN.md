# Codex Compass 3D

[English](README.md) · **简体中文**

**让 Codex 在长任务中及时发现漏掉的要求和越走越远的探索。** Compass 把需求原文保存在项目里，交付前逐项核对，还能在高成本操作执行前拦住偏航的路线。

[离线演示](#离线演示) · [安装](#安装) · [第一次使用](#第一次使用) · [操作手册](codex-flow/README.md) · [Apache 2.0](LICENSE)

## 3D 如何帮助长项目续做？

恢复会话时，用 `mainline` 核对当前阶段、停止的路线和下一步。用 `change list` 查看新增要求，用 `workspace` 核对额外改动和必过测试。高成本操作还要核对原始授权与正式复核结果。

[3D 使用与升级指南](codex-flow/GUIDE-3D.md) · [新旧版对照测试](TESTING.md) · [离线回放脚本](codex-flow/demo3d.py)

## 哪些问题容易被忽略？

你让 Codex 写一份监控方案，要求接入**至少 1,000 台设备**、采集间隔**不超过 5 秒**、历史记录**至少保存 5 年**。交付稿写了设备数和采集间隔，所有登记的关键词检查都通过了。唯独第三条消失了。

Compass 将原文中的每一条要求与验收条件、交付证据关联起来。在[离线演示](codex-flow/demo.py)中，即使模拟终审给出“通过”，原文核对仍然能发现漏掉的五年保存要求。

再看开发途中。你的目标是交付一套图像生成工作流。为了解决手指异常，Codex 从排查问题一路尝试到检测、分割，却仍然没有图像质量改善的证据。下一次批处理要不要放行？

```mermaid
flowchart LR
    A["手部修复路线待复核"] --> B{"准备批量处理什么？"}
    B --> C["继续手部修复"]
    B --> D["依赖手部结果的合成"]
    B --> E["独立的服装对照"]
    C --> F["暂停并复核"]
    D --> F
    E --> G["预算内放行"]
    classDef hold fill:#fff1da,stroke:#a85b07,color:#6b3604
    classDef allow fill:#dcfce7,stroke:#138154,color:#105436
    class F hold
    class G allow
```

Compass 可以按技术路线、模块或整个项目暂停相关操作。服装模块只要归属明确、符合原目标、预算有余量且没有全局限制，就可以继续。即使服装验收通过，手部问题也会保留。

在[五组真实 Codex 会话对照](TESTING.md)中，3C.1 在启动前拦住了两次应拒绝的请求，放行了六次符合预期的高成本请求。测试脚本记录实际启动情况，没有使用 GPU 进行训练或批量出图。

## 离线演示

只需 **Python 3.8+** 和标准库。演示使用临时项目和固定审查答卷，无需登录 Codex，也不会调用模型。

```powershell
git clone https://github.com/yukimiracle/codex-compass.git
Set-Location codex-compass
python -B -X utf8 codex-flow/demo.py
```

也可以[下载 ZIP](https://github.com/yukimiracle/codex-compass/archive/refs/heads/main.zip)。解压后，在包含 `codex-flow/` 的目录打开 PowerShell，执行最后一行。

| 在 JSON 输出中查找 | 说明 |
| --- | --- |
| `cases.final_omission.original_checks_passed` = `true` | 关键词检查没有发现漏项。 |
| `cases.final_omission.blocked` = `true` | 与原文比对后，交付被拦下。 |
| `cases.stale_audit.blocked` = `true` | 补齐要求后，旧的终审结果已失效。 |
| `all_expected` = `true` | 所有场景均符合预期，包括修正后重新验收通过。 |

**用中英文做同一项任务。** 运行 `python -B -X utf8 codex-flow/bilingual_demo.py`。将“至多 5 秒”改为“至少 5 秒”会触发复核，等价写法“≤ 5000 毫秒”可以通过。演示还会检查手部修复受限时，独立的服装批量任务能否继续。

[语言设置](codex-flow/GUIDE-3C.2.md)控制提示和反馈。两套规则同时核对原文。摘录须逐字保留，歧义、嵌套条件和跨语言改写仍需独立复核。

## 安装

需要支持[项目 Hooks](https://learn.chatgpt.com/docs/hooks) 的 Codex 客户端。以下是 Windows PowerShell 示例。请先备份目标项目中已有的 `AGENTS.md` 和 `.codex/hooks.json`。

**先选审查方式。** 风险升级时，默认可能在后台启动独立的 `codex exec`，发送活动类别、计数等摘要，并使用已登录账号的额度。如果只想使用本地规则，请在启动 Codex 和运行 Compass 命令的环境中先设置以下变量。已经运行的客户端需要从该环境重新启动。

```powershell
$env:CODEX_FLOW_REVIEW = "local"
```

这个设置只关闭 Compass 的后台模型调用。正式独立审查仍需要单独安排审查者。

1. **在下载或克隆的仓库根目录安装或升级。** 将示例路径替换为已有项目目录。

   ```powershell
   $project = "D:\Projects\example"
   python -B -X utf8 codex-flow/install.py "$project"
   Set-Location "$project"
   python -B -X utf8 codex-flow/flow.py doctor
   ```

   安装器复制 `codex-flow/`，合并上述两份配置，保留目标项目自己的 `LICENSE`。相同配置下重复安装应写入 0 个文件。

2. **审查五项 Hook。** 在 Codex 中核对实际脚本和路径。CLI 用户可用 `/hooks` 查看。请只信任已核实的定义，安装器不会代为授予信任。

3. **验证真实会话。** 在目标项目根目录新开 Codex 会话，请它执行一次 `Get-Location`。本轮结束后，从目标项目根目录再次运行 `doctor`，查看事件时间是否更新。仅有配置项显示 `OK`，还无法证明 Hook 实际触发过。

## 第一次使用

在目标项目的 Codex 会话里，像平时一样说明交付物和约束。例如，直接发送下面这段话。

> 请在 `docs/monitoring.md` 编写监控方案。设备接入不少于 1000 台，采集间隔不超过 5 秒，历史记录至少保存 5 年。请以 MON1 登记任务，动笔前先列出每条要求将在哪里验收。

确认任务 `MON1` 已登记，原始要求已保存在 `work-items/MON1/` 下。若登记不完整，请先按[操作手册](codex-flow/README.md)补齐，再使用项目级检查。

| 时机 | 操作 |
| --- | --- |
| 开发中 | 请 Codex 运行 `python -B -X utf8 codex-flow/flow.py watch`。遇到拦截时，先看 `holds` 和 `last_decision`，核对限制范围和原因。 |
| 换会话 | 请 Codex 用 `flow.py` 查看 `status` 和 `list`，确认继续同一任务后运行 `python -B -X utf8 codex-flow/flow.py attach MON1`。 |
| 交付前 | 从目标项目根目录运行 `python -B -X utf8 codex-flow/flow.py check MON1`。退出码非零表示尚未通过，请检查缺少的证据和审查项。 |

独立终端通常使用自己的会话键。检查特定会话时，在子命令前加 `--key <会话键>`。按任务编号执行 `check` 即可核对验收结果。

**需求有变时**，保留旧基线，先分析哪些模块会受影响，再复验相关项目。修改原始要求时，请建立新的任务版本。详见[变更流程](codex-flow/GUIDE-3B.md)。

## 如何实现

| 阶段 | Compass 做什么 |
| --- | --- |
| **恢复上下文** · `SessionStart` | 从磁盘读取当前关联任务，提供目标、约束和未完成项的简短摘要。 |
| **理解需求** · `UserPromptSubmit` | 建议任务等级，召回已批准的经验，标记可能的范围变更。严格任务的项目指令还要求分别提取两次原文，核对分歧。 |
| **执行前判断** · `PreToolUse` | 按已确认的目标、[模块依赖](codex-flow/scope.py)、路线限制和可选的共享预算，决定是否在命令启动前拒绝本次调用。 |
| **执行后观察** · `PostToolUse` | [分路线记录活动和验收进展](codex-flow/sentinel.py)。即使主模型没登记探索分支，连续升级研究手段也可能触发复核。 |
| **结束时复查** · `Stop` | 复查任务，必要时提醒纠偏。正式验收还会[回到原文](codex-flow/traceability.py)，核对当前文件和独立审查证据。 |

Hook 只能观察匹配的工具调用。复杂脚本可能隐藏实际行为，文件名也可能引发误判。高成本操作归属不明确时可能被拦截。费用、权限和部署仍需独立控制。

**公开项目之前**，请检查项目的忽略规则和 `work-items/`、`codex-flow/.local/` 和 `.codex/hooks.json`，避免提交需求原件、审查记录或本机路径。

## 继续了解

- [操作手册](codex-flow/README.md) · [原文核对](codex-flow/GUIDE-2.5.md) · [经验管理](codex-flow/GUIDE-3A.md) · [变更与复核](codex-flow/GUIDE-3B.md) · [自动监督](codex-flow/GUIDE-3C.md) · [风险隔离](codex-flow/GUIDE-3C.1.md)
- [测试方法和五组真实会话对照](TESTING.md) · [反馈问题](https://github.com/yukimiracle/codex-compass/issues)，请提供去除私人信息的最小复现示例。
- [历史版本 3C.2](https://github.com/yukimiracle/codex-compass/tree/3C.2) · [Apache License 2.0](LICENSE) · [随安装分发的许可证](codex-flow/LICENSE)

重新分发本工具或修改版时，请随附许可证，保留适用声明，并在修改过的文件中显著注明修改事实。具体要求见[许可证第 4 条](https://www.apache.org/licenses/LICENSE-2.0#redistribution)。

Codex Compass 独立开发，与 OpenAI 无官方隶属关系。
