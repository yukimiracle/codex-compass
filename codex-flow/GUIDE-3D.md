# Codex Compass 3D · 把下一步和验收依据带回会话

3D 在原有 [登记与验收](GUIDE-2.5.md)、[方向监督](GUIDE-3B.md) 和 [风险隔离](GUIDE-3C.1.md) 上增加主线记录、需求变更、改动归属和测试凭据。以下命令在已安装的项目根目录运行。示例里的编号、依据和路径要换成当前项目的真实内容。

## 安装和升级

从新包运行 `python -B -X utf8 codex-flow/install.py "D:\目标项目"`，在目标项目运行 `python -B -X utf8 codex-flow/flow.py doctor`，再按 [安装说明](README.md) 核对并信任 Hooks。保留项目自定义内容，遇冲突先比较差异。只需要本地判断时，在启动客户端之前设置 `$env:CODEX_FLOW_REVIEW = "local"`。默认后台审查可能调用已登录的 Codex CLI。

安装不会重写旧任务的基线。已冻结的旧任务可按原有登记项继续核对，无法追溯此前的目录变动。要启用工作清单和必过测试，按版本变更流程新建任务。升级后执行高成本操作仍需满足 3D 的原文授权检查。

## 恢复与纠偏

```powershell
$flow = "codex-flow/flow.py"
python -X utf8 $flow status
python -X utf8 $flow mainline
python -X utf8 $flow mainline focus --requirement R3 --phase "告警联调" --next "断开一个测试连接，检查值班端通知" --evidence "设备接入用例已通过"
python -X utf8 $flow change list
python -X utf8 $flow workspace
```

无关联时先用 `list` 和 `attach T1` 确认任务。若 Hook 提供了会话键，在命令名前加 `--key 会话键`。当前轮只读和禁止操作的要求在关联后仍有效。不要从其他会话的旧记录推断用户已经授权续做。

`work-items/T1/mainline.json` 是可重建的摘要。它列出阶段、需求、未过测试、近期依据、停走的路线、下一步和预算。多项重点可以重复指定 `--requirement`。在已登记的探索中，用 `direction redirect "三套配色无助于告警验收，停止美化看板" "用断线用例验证 R3"` 结束路线。恢复时，转向前的旧进度和旧重点失效。转向后仍要按要求做方向复核。

跨路线反复修改且没有验收进展时，系统会提醒回看主线。单纯阅读不累计这类消耗，重复运行同一种检测也不会被当成不断切换方法。提醒本身不冻结独立模块。正式方向复核判为偏航或冲突后，先纠正并重新做完整方向复核。

## 中途收到变更

`UserPromptSubmit` 会识别部分明确新增和修改要求，并用句子指纹去重。待办编号见 `change list`。该记录不会自动把聊天全文写入规格。务必另存用户原话并核对补充要求，即使规则未触发也要遵从最新指示。未处理项阻止交付。

1. 若用户确实撤回，执行 `change resolve CH-0001 withdrawn --evidence "用户明确撤回的依据"`。仅澄清原意且不影响验收时用 `clarified`。这两项依靠操作者如实记录。
2. 若验收改变，保留 T1，执行 `pause`，将原件和新增原话登记到 T2。完成两份独立提取、需求映射和预检后，用 `start T2 --previous T1 --reason "新增短信告警"` 建立候选版本。完成独立方向复核、用户确认和 `direction accept`。
3. 在关联 **T1** 的会话执行 `change resolve CH-0001 incorporated --revision T2 --evidence "用户确认纳入 T2 的依据"`。系统核对直接后继、采纳记录以及同一句原话在新原件中的验收映射。回到 T2 复验。早期版本遗留变更显示为 `@PREVIOUS_CHANGE`，已被取代的版本显示为 `@SUPERSEDED`。

## 登记开发范围和必过测试

在 `start` 前按需将下列字段合入 `spec.json`。示例假定已有 R3，且源码、测试都在这两个目录。

```json
{
  "work_roots": ["src", "tests"],
  "tests": [
    {
      "id": "Alarm",
      "requirement": "R3",
      "files": ["src/alarm.py", "tests/test_alarm.py"],
      "command": "python -B -m unittest tests.test_alarm"
    }
  ],
  "permissions": []
}
```

- 默认清点项目根目录，排除根下的流程目录、版本库、链接、常见缓存和构建目录。上限为 30000 个条目。大项目可指定互不重叠的 `work_roots`，范围外的普通修改不会被清点。清单按大小、修改时间和文件标识比对，能看到新增、删除和修改，无法保证发现刻意保留元数据的替换。
- 交付物和测试依赖已有归属。对其他改动执行 `workspace relate src/notify.py --requirement R3 --evidence "告警调用该通知适配器"`。确认为并行工作时执行 `workspace external src/other.py --evidence "另一任务的独立修改，已核实"`。归属只对本次文件状态有效。未归属时 `@WORKSPACE` 阻止交付。不要覆盖或清理他人改动。
- `tests[].command` 仅用于匹配事件。Compass 不会执行规格内的命令。先审查测试，再从项目根运行登记的单条命令。必须观察到匹配的 Bash 执行前后事件、整数退出码 0、关联交付物与所列文件的内容摘要一致。列全依赖，必要时增加独立检查。失败、遗漏、过期或无法验证的凭据显示为 `@TEST-Alarm`，修正后重跑。可识别但未登记的失败测试会提醒，同一命令重跑成功可清除提醒。
- `check`、`direction packet` 和 `submit` 会重新核对相关证据。文件变化可能要求重新复核。普通文件路径、归属说明和测试状态保存在本地，正式审查包可包含这些信息。后台自动审查仅增加汇总计数。

## 高成本操作

未设置 `permissions` 时，系统同时核对冻结目标、原文授权及验收模块。空列表限制所有受管高成本操作。若只允许特定入口，可配置如下内容，示例要求原件 SRC-0001 明确授权 Main 模块训练模型。

```json
{"permissions": [{"family": "train", "source": "SRC-0001", "module": "Main", "entry": "src/train.py"}]}
```

可用类别为 `train`、`dataset`、`bulk`、`deploy`。显式列表要逐项登记所需类别。入口为项目相对路径，`*` 覆盖该模块该类别的所有已识别入口。否定要求、预算和复核限制仍生效。只写入目标、篡改规格或提供错误模块的原文均无法补足授权。

## 验证边界

规则依赖客户端发送的事件、受支持的工具名称以及可识别的命令和语言模式。自定义包装脚本要明确登记。未启用 Hook 时可以手动查看状态和检查交付，执行前拦截与测试凭据可能缺失。复杂语义、外部环境和用户决定需要独立复核。用 `python -B -X utf8 codex-flow/demo3d.py` 离线回放 13 组场景。
