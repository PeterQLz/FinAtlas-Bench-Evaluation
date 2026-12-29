# FinAtlas-Bench Evaluation

FinAtlas-Bench 开放文本字段的离线评测设计稿。

当前版本 v0.1 只包含 Markdown。已设计宏观背景识别任务，以本地 Qwen3.5-4B 判断预测答案与参考锚点的语义对应关系，再计算不加权的 Precision、Recall 和 F1。所有提示词与配置尚待小样验证，没有已验证的裁判准确率或模型排名。

## 文档

| 文档 | 内容 |
| --- | --- |
| [宏观背景任务](docs/macro-task.md) | 任务边界、数据字段、输入输出与参考版本 |
| [匹配规则](docs/matching-rules.md) | 同义改写、粒度、时态、数字、重复与复合答案 |
| [评测流程](docs/evaluation.md) | 从答案生成到匹配校验和 P/R/F1 汇总 |
| [被测模型提示词](prompts/macro-extraction.md) | 提取宏观背景锚点 |
| [Qwen3.5-4B 裁判提示词](prompts/macro-judge.md) | 语义判断、列表配对与结构化结果 |
| [裁判验证计划](docs/judge-validation.md) | 可靠性、稳定性与参考边界问题 |

## 当前决策

- Task 1 为宏观背景识别。Task 2 预留为因果关系任务，尚未定义提示词和评分。
- 采用 FinAtlas-Bench 的 Macro_Event 作为参考字段，允许语义等价表达。
- 裁判采用本地 Qwen/Qwen3.5-4B，使用纯文本输入。
- 被测模型只输出锚点列表，不要求证据、解释或 confidence。
- Judge 只接收带 ID 的参考锚点和预测锚点。
- confidence 不参与输入、配对或评分，全部等权。
- 单篇完成匹配，全库按事件计数汇总 micro P/R/F1。另报空参考误报与格式失败。
- 原始参考的复合项目和同义重叠会影响分数，正式发布前应冻结处理口径，详见匹配规则。当前 v0.1 保留原始项目逐项计分，不声称这些问题已经解决。

## 数据与来源

原始数据见 [FinAtlas](https://github.com/PeterQLz/FinAtlas)。本仓库记录任务及评分协议，不重新托管数据、权重、原始新闻或模型生成结果。

本轮设计依据的公开数据提交为 bc00a1d0ba7ee2c9526a0edd576ce887162f6958。以全部 2,000 条 Macro_Event 的读取和 1,717 个原始锚点的完整阅读为基础，未逐篇人工核验 2,000 篇原文。

模型用法参照 [Qwen3.5-4B 官方模型卡](https://huggingface.co/Qwen/Qwen3.5-4B)。自动语义评分的方法参考 [ALCE，第 3 节](https://aclanthology.org/2023.emnlp-main.398.pdf)。本任务的锚点定义、列表匹配及评分约定是本项目的设计选择。
