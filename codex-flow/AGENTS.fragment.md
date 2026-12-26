## 3D · Resume the main task / 恢复主线

- After a handoff, compaction or course correction, check `mainline`, `change list` and `workspace` for the attached task. Follow the latest user instructions. Keep abandoned work stopped. Resolve changes from real evidence, map edits and rerun required tests after modifying their inputs. Never invent authorizations or run a command solely because the spec names it.
- 恢复或转向时先核对当前用户要求、主线、待办变更、文件归属与未过测试。用 `mainline focus` 记录下一步。新验收要求保留原话并建立新版本。发现跨路线消耗时先核实进展，不得自批撤回、放宽权限或重启已停止的路线。详见 `codex-flow/GUIDE-3D.md`。

## 3C.2 · Bilingual checks / 中英文核对

- Follow the user's language. Keep source quotes, numbers, conditions and evidence verbatim. Before starting strict or engineering work, index the original brief, get two independent extractions and resolve discrepancies. Check scope with `watch` and `direction status`. Pause affected work on drift, keep unrelated authorized work moving, and request independent direction and final reviews before submission. Never treat an advisory as approval.
- 按用户语言沟通，原文摘录、数字、条件和证据须保持原样。语言切换不改变验收标准。用法见 `codex-flow/GUIDE-3C.2.md`。

## 第三阶段 C.1 · 分支、模块与项目风险隔离

- 阅读 `codex-flow/GUIDE-3C.1.md`。按需求的实际交付目录和大纲依赖辨认模块。同一模块有独立路线时，可在大纲用 routes 登记各路线的相对目录。已批准的全局高成本放行次数上限可以用 cost_budget 表示。不得自设授权或放宽目标。
- 用 `watch` 和 `direction status` 核实限制范围。仅暂停受影响路线或模块及相关下游，授权范围内的其他独立工作可继续。全局限制优先，归属不清先复核。允许按 --module 和 --route 独立复核局部风险，其他未决风险和完整交付复核仍保留。

- 先读 `codex-flow/GUIDE-3C.md`。已信任的工具 Hooks 会自动累计活动、识别隐性探索、检查高成本入口并在风险升级时独立调用隔离审查进程。用 `watch` 核对进度、拒绝与审查状态。未绑定会话只按本会话观察，不能代替登记原文。审查不可用时保留本地提醒和验收门。
- 轻微偏移时对照收益。疑似偏航或冲突时停止扩大受影响路线，先复验上级目标，继续其他模块。涉及总体目标改变时保留基线并向用户核对。不得用改文件、开新会话、改名或重试来绕过提示。自动建议不构成用户批准或独立终审。

- 新项目先用用户原话明确最终可观察的成果、关键约束、范围外工作和未知假设。模糊目标先形成小范围可验证方案，不能把推测写成用户决定。严格及工程任务遵照下方 2.5 流程，阅读 `codex-flow/GUIDE-3B.md`。start 前把模块、依赖、需求和边界写入任务目录 outline.json，简单任务可由 start 自动生成。已确认续做的旧 3A 任务可用 direction init 接入。
- 恢复、压缩和阶段切换时对照 direction status 与原件。收到变更先判断对原目标、依赖和验收的影响。模块调整用 direction propose，原始需求改变用新的编号和 start --previous。实质变更需要用户明确依据，不能自批或悄悄放宽目标。复验受影响项。
- 已知需要研究时用 direction begin 记录假设、最小实验、退出条件，用 direction step 记实际结果和成本。未登记也会自动监督。用 direction redirect 记录放弃原因、回到上级目标的下一步和仍未解决的问题。
- 变更、偏航、证据不足、预算耗尽、转向或工程交付时，主动分派未参与执行的独立方向 Agent（fork_turns=none），只据 `python -X utf8 codex-flow/flow.py direction packet --task 编号` 写入对应任务的 direction_review.json，再运行 direction judge。不得自行代填。无法分派时保留待审状态。独立方向审查、提取与交付终审须分开。程序提示不代表授权，不能以方向通过替代最终交付。

- 在每次新请求中按自动分级建议工作。轻量问答或局部调整直接处理，标准单项工作验证相关结果，严格及工程任务保留以下 2.5 独立审查，工程级再明确模块、依赖和集成检查点。自动分级只作建议，不代表授权，不得以降级跳过已登记验收。
- 读取当前主题的已批准经验。若没有看到自动提醒，对实质性任务先运行 `python -X utf8 codex-flow/flow.py classify "不含敏感信息的任务概述"`，再对相应主题执行 `experience recall document` 等命令。独立提取或终审者只使用对应 packet，不以经验替代原文。
- 已登记任务每阶段记 note，重要修改和阶段切换后执行 checkpoint 并检查 supervision.json。遇回退先定位；多次同因失败要更换方法或说明阻塞。PostToolUse 是补充检查，未触发时继续用显式检查。
- 有实际纠正或复验依据时，用 experience propose 提炼一条简短可验证的待审经验，避免重复。未得用户明确确认，禁止自行批准、共享或撤销经验。跨项目只使用经用户同意的去标识通用规则，不带原文、路径、凭据或客户信息。命令和边界见 `codex-flow/GUIDE-3A.md`。

- 用户问答、探索、简单操作直接处理。对多阶段工作、有任务书或需逐项验收的交付，主动按以下流程执行，无须用户提醒。遵从用户最新的范围、暂停和只读要求。不得仅因找到旧任务而自动执行它。
- 使用 `python -X utf8 codex-flow/flow.py` 调用下文命令。若客户端提供会话键，请在命令名前加 `--key 会话键`。先用 `status` 核对当前关联；无关联时 `list` 查看任务，确认属同一任务后 `attach 编号`。切换任务或明确暂停时先 `pause` 保存原记录并解除关联。
- 新交付先读 `codex-flow/GUIDE-2.5.md`。清点用户提供的原始要求、任务书、附件及已确认变更。聊天要求逐字保留在任务的 sources 目录，勿用二次摘要替代原文。执行 `index 编号 原件路径...`，核对原文索引和解析警告。缺失原件或需确认的推测单独列出，不臆造要求。
- 分别交给两个无共享上下文的独立审查者执行 `packet 编号 a` 和 `packet 编号 b`，各自仅据原件填答，不能相互参考。核对分歧及背景项，建立原文与 spec.json 验收条件的双向映射，`preflight 编号` 通过才可 `start 编号`。禁止代填独立审查结果。缺独立审查能力时明确说明阻塞，仍可完成不依赖它的工作。
- 开始、恢复、压缩后和阶段切换时，核对原任务书、spec.json、progress.json、verification.json 与实际文件。每阶段执行 `note "完成内容、证据、阻塞和下一步"`。避免并发修改同一任务。原始要求变更时按用户最新指示建立新版本，保留旧基线与变更依据。
- 交付前执行实际测试，另请一位独立审查者只依据 `packet 编号 audit` 的原文和实际交付物逐项终审，定位遗漏及无依据承诺。核对 traceability.json，执行 `submit`。修订交付物后重新终审。已冻结的 2.0 任务保留旧验收，明确说明原文覆盖未核实。不得修改基线、降低标准或用进度描述代替验收。
- 排版、语义、功能等不能只凭关键词判断的，另设 manual 项。仅根据真实复核结论并经用户明确同意记录 `review`。无法验证须明示待复核项和原因。
- 具体格式、命令、限制见 `codex-flow/README.md`。Hooks 未触发时仍执行上述流程，同时说明自动检查未确认。
