# 3C.2 · Chinese and English / 中英文支持

Compass runs both sets of rules on the original text. The display language does not select a different set of checks. English and Chinese task briefs can include code and paths. Keep excerpts and evidence verbatim, including numbers, operators and units. Cross-language paraphrases still need independent review.

Compass 直接对原文执行两套规则。显示语言不会切换验收标准。任务书可以混用英文代码和中文描述，提取与终审都要逐字引用原件或交付物，保留数字、比较方向和单位。跨语言转述仍需独立复核。

## Language / 语言选择

Use `CODEX_FLOW_LANG=en` or `CODEX_FLOW_LANG=zh` to pin the language of the main prompts and feedback. With `auto`, hooks infer it from user prompts and retain the session preference for brief follow-ups. Use `--lang en` or `--lang zh` before a CLI command for a single invocation. Some diagnostics and older guides remain in Chinese.

默认的 `auto` 按用户提示推断语言，短指令沿用会话语言。环境变量 `CODEX_FLOW_LANG` 可指定 `en` 或 `zh`，也可以在子命令前加 `--lang en` 或 `--lang zh`。部分底层诊断和旧指南仍为中文。

## Reproduce / 复验

```sh
python codex-flow/flow.py classify "Prepare a formal acceptance report with evidence."
python codex-flow/flow.py classify "编写附验收证据的正式验收报告。"
python codex-flow/bilingual_demo.py
```

The demo uses temporary projects and deterministic reviewer responses. It exercises the CLI and hook handlers without a model, network connection or real training. It checks each language against expected decisions, including both failures and valid alternatives. It cannot measure model translation quality or prove general accuracy.

演示使用临时项目和固定的评审答卷，运行真实命令行和 Hook 处理程序。无需联网、调用模型或启动实际训练。逐项核对两种语言的预期结果，包含必须拦截和应当放行的情况。结果不能代表模型翻译质量或通用准确率。
