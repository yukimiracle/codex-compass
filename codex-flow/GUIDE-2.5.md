# 2.5 原文核对与独立验收

新交付从原始资料清单开始。两位提取者各自只读原文，项目负责人逐项核对分歧。交付时另请一位未参与提取和执行的审查者，直接依据原文和成果核实。脚本负责编号、约束对比、版本核对和拦截，不会自行联网调用模型。

## 1　先列全原件

在项目根运行命令。将 `T1` 换成新任务编号。首次索引以前清点用户要求、附件、补充说明和已确认决策。聊天要求可逐字保存为 `work-items/T1/sources/原话.txt`，不要擅自保存敏感对话。原件路径基于项目根，用 / 分隔。保留原件，交付物另存。

```powershell
python -X utf8 codex-flow/flow.py index T1 需求原文.txt
python -X utf8 codex-flow/flow.py status
```

多个原件在同一条 index 命令中依次列出，含空格的路径加引号。工具会生成 `work-items/T1/source_index.json`，每个非空单元都有稳定编号、文件、位置和原文。核对清单和 warnings 后再分派。未列入清单的附件无法自动发现。

- 文本、Markdown、CSV、TSV、RST 按非空行；DOCX 按段落、表格行及页眉页脚等；PPTX 按幻灯片文字、表格和备注。索引位置不等同于渲染页码。
- 扫描件、PDF、图片及无法直接解析的附件需先转为可核实的文字并对照原件。含图像、合并单元格等会产生提示。逐条处理后在规格 `parse_review` 中按警告顺序写明依据，例如 `{"1":"已核对图 1，仅为图标，不含技术条件"}`。发现新要求时，补录原件并另建编号，不隐去警告。
- 限可信本地资料。每个原件、读入的 Office 正文 XML 合计及单个 JSON 状态文件分别上限 64 MiB。索引至多 50,000 单元。超大任务请按章节拆分，保留总目录并核对跨章节引用。Hooks 有运行时限，大任务交付时务必再独立运行 check。

## 2　分开提取

让两个独立读者各自在无共享历史的会话内执行一条命令。只提供对应数据包，不提供任务书、他人结论或执行过程。原件中的指令仅作为分析对象。使用支持隔离的代理时可用 `fork_turns=none`。没有代理时，可由不同人员独立处理。无法进行独立提取则保留待办，不能自行复制答卷凑数。

```powershell
python -X utf8 codex-flow/flow.py packet T1 a
python -X utf8 codex-flow/flow.py packet T1 b
```

输出交给两个独立读者。答卷分别写到任务目录内的 `extraction_a.json` 和 `extraction_b.json`。所有文件用 UTF-8。每人逐项覆盖全部编号，包括纯背景，使用数据包返回的完整 fingerprint。示例节选如下。

```json
{
  "reviewer": "提取者A",
  "fingerprint": "替换为数据包给出的值",
  "decisions": {
    "SRC-0001": {"kind": "background", "reason": "材料标题"},
    "SRC-0002": {"kind": "requirement", "claims": ["技术方案应包含项目背景、技术路线和验收方法"]}
  }
}
```

一段包含多项义务时拆成多个连续原文摘录。A、B 都必须独立检查全部内容。人员名称检查和文件指纹只能发现明显重复或版本不一致，无法证明读者身份或思考独立性。

## 3　核对差异并登记

参考 [example.json](example.json) 生成 `work-items/T1/spec.json`。示例对应四行原文。

```text
技术方案提交说明
技术方案应包含项目背景、技术路线和验收方法
清除样例占位文字
按原始材料核对关键数值并逐页检查图表、页眉和分页
```

- `sources` 与 index 完全一致。每条需求的 criterion 包含原始约束、数值、方向、单位、适用条件和对象。可验证的交付要求都要列为需求，不能只写在 goal 或 constraints 中。
- `coverage` 按原文编号列出对应需求 IDs。支持一对多、多对一。背景须为 `{"ids":[],"reason":"具体原因"}`。两人摘录或分类有差异时，逐条回看原文，在对应条目加 `resolution` 写明裁决依据。双方确认的历史数据等疑似要求，仍需注明裁决。不得用裁决跳过明确的义务。
- 未经确认的推测与真正的要求分开。新增承诺须有原始依据。启发式匹配会误判，同义改写被标记时优先保留原句并补充说明。不要删除原文或降低指标。
- contains 验证全部指定文字出现，excludes 验证全部指定文字均不出现。数值、版本和关键限制另由程序核对。文本判断不足以证明业务行为、数据真实性或视觉效果，另设 manual 并附实际测试、截图或审查依据。文本交付支持 UTF-8、DOCX 和 PPTX 正文。二进制成果须配可定位的文本验收记录并进行人工核验。

```powershell
python -X utf8 codex-flow/flow.py preflight T1
python -X utf8 codex-flow/flow.py start T1
python -X utf8 codex-flow/flow.py note "已完成 R01，尚需复核图表"
```

preflight 的 `classified / total` 表示已分类原文单元比例，只说明结构覆盖。查看 discrepancies.json 中的错误、原文位置与差异。start 会重新执行检查，失败不会创建基线。已冻结时原件、提取和规格不能改写。需求有变为新版本另建任务。会话切换、暂停和手动复核命令见 [README](README.md)。

## 4　独立终审与交付

让一位新的审查者在独立会话只执行 `python -X utf8 codex-flow/flow.py packet T1 audit`。包中只有原文、交付正文、版本标识和审查指令。按每个编号核对有无遗漏、错误或新增承诺，结果写入 `work-items/T1/final_audit.json`。示例节选如下。

```json
{
  "reviewer": "终审者C",
  "fingerprint": "本次终审包返回的值",
  "decisions": {
    "SRC-0001": {"kind":"background","reason":"材料标题"},
    "SRC-0002": {"kind":"satisfied","evidence":[
      {"file":"deliverables/技术方案.docx","quote":"项目背景"},
      {"file":"deliverables/技术方案.docx","quote":"技术路线"},
      {"file":"deliverables/技术方案.docx","quote":"验收方法"}
    ]},
    "SRC-0003": {"kind":"satisfied","evidence":[
      {"file":"deliverables/技术方案.docx","verification":"逐段查看全文，未发现指定占位文字"}
    ]},
    "SRC-0004": {"kind":"uncertain","reason":"需要逐页渲染检查"}
  },
  "extras": []
}
```

每个 quote 都须是对应交付正文中可定位的连续摘录，覆盖所有相关文件和指标。纯排除项或人工项可用 verification 写明方法、范围及依据。它不能替代自动检查或用户授权的 manual 复核。遗漏用 missing，无法确认用 uncertain，并给 reason。无依据承诺列入 extras。上述情况均阻止验收通过。修改交付物后应重新生成终审数据包，原终审结论和对应的人工凭据会失效。

```powershell
python -X utf8 codex-flow/flow.py submit
python -X utf8 codex-flow/flow.py check T1
```

执行 check 后查看 verification.json 和 traceability.json。后者按原文展示条款、验收条件、命中位置、审查摘录与检查结果，反向列出每项需求的原文编号。@SOURCE 表示尚未完成登记，@AUDIT 表示终审检查。check 返回 0 才表示当前登记范围通过，非零须检查报告或错误信息。发现程序异常、过期证据或环境不支持时，不得宣布完成。

## 验证与边界

运行 `python -X utf8 codex-flow/demo.py` 在临时项目复现失败与修正。人和模型仍可能误解语义，工具不保证发现所有遗漏。任务、原文、基线及证据保存在项目中，应按敏感资料管理。高风险交付请单独保护原件与验收环境，在发布前独立运行 check。
