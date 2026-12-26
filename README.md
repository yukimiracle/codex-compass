# Codex Compass

**让 Codex 在长任务里记住原始要求，发现偏航，并在交付前逐项复核。**

Codex Compass 是面向 Codex 项目的第三方工具，使用 Python、项目指令和五项 Hooks。当前版本 **3C.1.1**，适合在有明确交付结果、需要多次迭代的项目中试用。

[下载 3C.1.1](https://github.com/yukimiracle/codex-compass/archive/refs/tags/3C.1.1.zip) · [Apache 2.0](LICENSE) · [安装与命令](codex-flow/README.md) · [风险隔离](codex-flow/GUIDE-3C.1.md) · [测试与限制](TESTING.md)

## 为什么做这个工具

假设目标是交付一套图像生成工作流。修复手指细节时，排查逐渐变成尝试检测、分割、收集训练集，最后准备训练模型。每一步都能解释，却一直没有证据说明成图质量有所改善。

这时工具会对照原始目标和近期活动，在可识别的高成本入口执行前检查范围。手部路线需要复核时，已经纳入目标的独立服装批处理可以继续。如果合成模块依赖手部结果，其高成本操作也会受限。

| 遇到的问题 | 如何处理 |
| --- | --- |
| 最开始就漏了一条需求 | 保留原件，独立提取两次，检查分歧。终审者直接核对原件与交付物。 |
| 换会话后遗忘约束 | 在项目中保留验收基线和进展。确认继续同一任务后，用编号重新关联。 |
| 开发中增删模块或调整目标 | 先记录变更依据，分析依赖与受影响的验收项，再复验。 |
| 探索越来越深却没有新结果 | 按路线记录活动和实际进展，检查高成本入口，必要时触发独立方向审查。 |
| 同一问题反复出现 | 保存待审经验。经用户确认后才生效，跨项目共享也需要明确同意。 |

## 先试再装

本地规则使用 Python 3.8+ 标准库。以下为 PowerShell 示例，已在 Windows 上验证。在解压后的仓库根目录运行演示即可，无需安装依赖或登录 Codex。

```powershell
python -B -X utf8 codex-flow/demo.py
```

演示在临时目录重现漏项、约束变动和修正后的验收。末尾的 `"all_expected": true` 表示结果符合预期。

### 接入自己的项目

**先决定是否允许后台模型审查。** 默认情况下，风险升级时可能调用本机 `codex exec`，发送活动类别与计数摘要，使用已登录账号的额度。如只需本地规则，请在启动 Codex 和运行项目命令的环境中先设置 `$env:CODEX_FLOW_REVIEW = "local"`。已运行的客户端需要从相应环境重新启动。这个开关只关闭本工具的后台模型调用。

1. 选择已有的目标项目，备份其 `AGENTS.md` 和 `.codex/hooks.json`。从本仓库根目录运行安装器，将示例路径换成目标项目路径。

   ```powershell
   $project = "D:\Projects\example"
   python -B -X utf8 codex-flow/install.py "$project"
   python -B -X utf8 "$project/codex-flow/flow.py" doctor
   ```

2. 安装器复制 `codex-flow/`，合并项目指令和 Hook 配置。检查实际脚本和路径，确认可信后在 Codex 中逐项审查 SessionStart、UserPromptSubmit、PreToolUse、PostToolUse 和 Stop。安装器不会代你授予信任。
3. 在目标项目根目录新开会话，执行一次普通命令。再次运行 `doctor` 核对事件时间。配置检查通过只能说明文件匹配。执行前拦截还依赖客户端实际触发 PreToolUse。

## 使用边界

- 分支指一条技术路线，与 Git 分支无关。已有项目继续使用 `codex-flow/` 目录。区分同模块的多条路线时，按[配置示例](codex-flow/GUIDE-3C.1.md)设置 `routes` 和依赖关系。
- 项目级规则依赖已登记的任务和当前会话关联。Hooks 无法保证每次都完整理解任务，复杂包装命令和脚本内部行为也可能漏检。昂贵操作仍应有独立的权限和预算控制。
- 在目标项目中单独检查版本控制规则。`work-items/` 可能含需求原文、验收证据和审查记录，`.codex/hooks.json` 可能含本机路径。公开前请核对待提交内容。本仓库根目录的忽略规则不会自动复制到目标项目。

## 许可证

Codex Compass 的代码、模板和随附文档采用 [Apache License 2.0](LICENSE)（`Apache-2.0`）。安装器把同一份许可证放在目标项目的 [codex-flow/LICENSE](codex-flow/LICENSE) 中，保留项目根目录原有的许可证。安装这套工具不会替你的业务代码选择许可证。

从 3C.1 升级时，请在新版解压目录运行安装器。重新分发本工具或修改版时，请随附许可证，保留适用的声明，并在修改过的文件中显著注明修改事实。具体要求见[许可证第 4 条](https://www.apache.org/licenses/LICENSE-2.0#redistribution)。

## 深入使用

[需求登记与终审](codex-flow/GUIDE-2.5.md) · [持续监督与经验管理](codex-flow/GUIDE-3A.md) · [需求变更与方向复核](codex-flow/GUIDE-3B.md) · [自动监督与数据范围](codex-flow/GUIDE-3C.md) · [三级风险隔离](codex-flow/GUIDE-3C.1.md)

本项目独立开发，与 OpenAI 无官方隶属关系。
