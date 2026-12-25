# 3A 使用指南

3A 在 [2.5 的原文核对和验收](GUIDE-2.5.md) 基础上增加任务自动分级、持续监督和长期经验积累。**新会话可以复用已批准的相关经验。换到其他项目时，只有个人范围的经验随同一份个人库生效。** 原任务的进度和证据仍留在原项目。

## 1　安装后先确认四个事件

按 [安装说明](README.md) 从单独的模板目录安装或升级。使用项目根目录打开本地 Codex。在「设置 → Hooks」或 CLI 的 `/hooks` 中核对脚本路径、命令和信任状态，再开新会话。升级后尤其要审查新增的第四项 `PostToolUse`。每个新项目都需核对自己的权限。

| 事件 | 在何时发挥作用 |
| --- | --- |
| SessionStart | 启动、恢复或压缩后加载任务，已有分级时补充相关经验 |
| UserPromptSubmit | 按新消息判断任务等级和主题，读取已批准的经验 |
| PostToolUse | 匹配的命令或编辑完成后检查已关联任务，发现回退及时提醒 |
| Stop | 本轮收尾时复验，按原有条件最多追加一轮修复 |

未信任第四项时，原有三个已信任事件仍可工作，工具操作后的即时提醒不生效。监督依赖客户端事件和显式检查，不在关机后运行，也不能撤销已经完成的操作。

## 2　先判断工作规模

| 等级 | 例子 | 建议处理方式 |
| --- | --- | --- |
| 轻量 light | 解释概念、改错字 | 回答问题或核对局部改动 |
| 标准 standard | 新增单个接口 | 测试直接受影响的功能 |
| 严格 strict | 技术方案、论文、逐项验收 | 按 2.5 登记原文、独立提取和终审 |
| 工程 engineering | 跨模块联调、数据库迁移 | 在严格验收基础上拆分依赖，分阶段做集成与回归检查 |

分级是本地规则给出的建议。用户的实际要求优先，已有基线继续有效。只读问答和暂停不触发自动返工。可在项目根预览分类。

```powershell
python -X utf8 codex-flow/flow.py classify "按招标文件编写技术方案"
python -X utf8 codex-flow/flow.py status
```

## 3　在执行中发现问题

已关联任务在原件、规格、基线、答卷、复核记录或交付物的文件信息变化后复验。连续无变化时，每 8 次匹配的工具事件复验一次。阶段结束可执行 `python -X utf8 codex-flow/flow.py checkpoint`。非零退出表示尚未通过或检查异常，具体见任务目录下的 `verification.json`。

已通过项回退时会提醒。连续两次显式 `checkpoint` 或 `submit` 得到相同失败时，流程提示改换排查方法并停止重复的自动返工。常规工具事件不累加失败次数。`supervision.json` 保留最近 32 条监督记录。没有关联任务时，分级与经验提示仍可使用，但不会扫描整个项目。

## 4　让经验经过复核再生效

重复失败或先前失败项恢复通过时，系统可生成去重的待审建议。具体纠错方法也可手动登记。候选 `pending` 保存在项目内，默认不注入、不拦截。以下 PowerShell 示例只创建候选。

```powershell
$flow = "codex-flow/flow.py"
$rule = python -X utf8 $flow experience propose document "交付前清理样例占位文字" --evidence "上次复核在封面发现样例占位文字" --forbid "此处填写" --ext .docx | ConvertFrom-Json
python -X utf8 $flow experience list
```

核实提议、适用范围和证据。用户明确同意后，选择 `project` 仅用于本项目，或选择 `personal` 在多个项目复用。`--confirmed` 是手动确认参数，不能代替用户授权。

```powershell
$scope = "project"
python -X utf8 $flow experience approve $rule.id --scope $scope --confirmed
python -X utf8 $flow experience recall document
```

要将已批准的项目经验转为个人经验，先单独确认跨项目权限，再将上面的 `$scope` 改为 `"personal"` 并执行批准命令。项目记录变成 `published`，仅保留来源。个人记录为 `active`。

如用户要求撤销，请按当前生效范围执行下行。在新终端中应将变量换成实际路径、编号和范围。撤销后状态为 `revoked`，不再注入，也不自动恢复原项目级规则。重新启用需再次明确批准。撤销无法收回已经发给模型的内容。

```powershell
python -X utf8 $flow experience revoke $rule.id --scope $scope --confirmed
```

- **提示**可选主题为 `document`、`research`、`data`、`software`、`general`。每次最多补充 5 条，优先匹配具体主题、项目范围和近期更新。建议文字本身不会作为命令执行。
- **验收约束**仅在同时设置 `--forbid` 和 `--ext` 并批准后生效。检查已登记的对应扩展名文件，按区分大小写的文字匹配。命中或不可读时验收失败。检查不限于召回的 5 条，也不按本轮主题过滤。个人级禁用文字会影响共享该库的其他项目，请谨慎选择。仅要提醒可同时省略这两个参数。

## 5　换项目、迁移与排障

项目库位于 `codex-flow/.local/lessons/`。个人库默认位于 `~/.codex-flow/lessons/`。同一用户的不同 3A 项目可共用它。可给客户端和终端指定相同的绝对目录 `CODEX_FLOW_HOME`，程序会在其下使用 `lessons/`。换电脑时先审查再迁移个人记录，不要把项目的 `.local` 或任务原件当模板分发。

个人库只写入经验编号、主题、建议、禁用文字、扩展名、状态和更新时间。原始证据留在项目中。建议和禁用文字会进入相关模型上下文，写入前请去除客户名、身份信息、凭据和项目专有内容，自动筛查不能替代人工核对。

在两个项目根目录分别运行 `python -X utf8 codex-flow/flow.py doctor`，核对库路径、经验数量及最新事件时间。再运行 `python -X utf8 codex-flow/flow.py experience recall document` 核验目标主题。若召回结果正确但新会话无提示，检查客户端的运行账户、环境变量、项目目录和 Hook 信任。静态配置通过不代表客户端已实际触发。
