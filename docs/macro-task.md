# FinAtlas-Bench Macro Event Anchor Extraction Task

## 任务背景

理解金融文本中的情感和风险信息，需要识别其外部环境。一篇报道可能同时讨论货币政策、市场变化与行业需求，单独判断“是否包含宏观事件”无法体现模型是否真正识别了具体内容。

宏观背景识别要求模型提取这些内容，并用简短锚点表达。任务覆盖具体事件、政策发展、经济市场变化和行业背景，保留 FinAtlas-Bench 的 Macro_Event 字段所描述的信息范围。

## 测试能力

- 识别文本涉及的相关宏观背景。
- 区分同一文本中的不同事件或变化。
- 准确表达主体、方向及预期或已发生等状态。
- 完整覆盖相关信息，并避免重复或额外抽取。

## 数据与字段

| 字段 | 模型是否可见 | 用途 |
| --- | --- | --- |
| Text | 是 | 金融文本 |
| Timestamp | 是 | 时间背景 |
| Macro_Event 的 anchor | 否 | 参考答案 |

每个参考项目保存一个宏观背景锚点。部分项目直接保存为字符串，部分保存为含 anchor 的对象。评分统一使用锚点文字，confidence 不参与评分。

本版本依据的原始数据共有 2,000 篇文本，其中 846 篇包含宏观锚点，1,154 篇参考为空，共有 1,717 个参考锚点。文本涵盖新闻、推文与财报。

## 输入和输出

被测模型接收原文、时间戳和统一任务说明，输出英文锚点列表。锚点可以是事件名称，也可以是简短的状态或变化描述。原文中没有符合任务范围的背景时，模型返回空列表。

示例输出

```json
{"events":["China cuts benchmark lending rate","Coronavirus outbreak"]}
```

模型不需要提供出处、解释或置信度。时间戳用于理解上下文，不应被用于凭外部记忆补充原文没有讨论的事件。

## 结果评价

模型答案通过 [语义匹配](matching-rules.md) 与参考答案比较。正确匹配的项目用于计算 Precision、Recall 和 F1，具体流程见 [评测说明](evaluation.md)。市场周期标签不纳入本任务。

## 数据来源

[FinAtlas 原始仓库](https://github.com/PeterQLz/FinAtlas)提供完整数据。本评测说明对应提交 [bc00a1d](https://github.com/PeterQLz/FinAtlas/tree/bc00a1d0ba7ee2c9526a0edd576ce887162f6958) 中的 FinAtlas_Bench.parquet。
