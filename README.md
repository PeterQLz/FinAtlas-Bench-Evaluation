# FinAtlas-Bench Macro Event Anchor Extraction Task

FinAtlas-Bench 为金融文本提供宏观背景、风险暴露、因果关系、实体关系和措辞差异五个维度的标注。除用于分类的离散标签外，数据集还包含宏观事件锚点、风险来源及因果路径等文本描述。这些描述支持对模型的金融语义理解与抽取能力进行更细致的评测。

本仓库介绍开放文本字段的评测任务及流程。当前提供第一个任务——**宏观背景识别（Macroeconomic Context Identification）**，后续将扩展因果关系任务。当前文档描述评测方法，尚未公布裁判验证结果或模型成绩。

## 这个任务测试什么

宏观背景识别考察模型能否从金融文本中识别相关的外部事件、政策发展、经济市场变化及行业背景。例如，模型需要识别报道中的利率调整、通胀变化、疫情冲击或供应链变化，并用简短文字准确表达。

评测同时关注识别的准确性和完整性。模型既要找出参考答案中的背景信息，也应避免额外输出不对应的事件。不同的文字表达可以获得相同的匹配结果。

## 使用哪些字段

任务使用 [FinAtlas](https://github.com/PeterQLz/FinAtlas) 仓库中的 FinAtlas_Bench.parquet。

| 字段 | 用途 |
| --- | --- |
| Text | 提供给被测模型的金融文本 |
| Timestamp | 提供给被测模型的时间背景 |
| Macro_Event 中的 anchor | 作为评分时的参考答案 |

当 Macro_Event 的项目直接以字符串保存时，该字符串即为参考锚点。参考答案只用于评分。confidence 不参与评测，所有锚点等权。

## 如何评测

```mermaid
flowchart TD
    A["FinAtlas-Bench"] --> B["金融文本 Text 与时间 Timestamp"]
    B --> C["被测模型识别宏观背景"]
    C --> D["预测锚点列表"]
    A --> E["参考锚点 Macro_Event"]
    D --> F["本地 Qwen3.5-4B 判断语义对应关系"]
    E --> F
    F --> G["得到匹配项、额外预测及遗漏项"]
    G --> H["汇总全部样本"]
    H --> I["Precision · Recall · F1"]
```

1. **模型作答。** 向被测模型提供金融文本、时间戳及统一任务说明，由模型输出宏观背景锚点列表。
2. **语义匹配。** 将预测锚点与同篇文本的参考锚点交给本地 Qwen3.5-4B。裁判判断两者是否描述同一个事件或背景变化，允许同义改写和合理省略。
3. **统计结果。** 每个预测和参考最多匹配一次。成功对应的项目计为正确识别，未对应的预测计为额外预测，未被覆盖的参考计为遗漏。
4. **计算指标。** 汇总全部样本的匹配结果，计算不加权的 Precision、Recall 和 F1。

## 一个例子

| 内容 | 示例 |
| --- | --- |
| 文本讨论的背景 | 中国下调基准贷款利率，疫情影响经济 |
| 参考答案 | China cuts benchmark lending rate<br>Coronavirus epidemic impacts economy |
| 模型答案 | China lowers its benchmark lending rate<br>Coronavirus outbreak |
| 匹配结果 | 两个锚点均可匹配，模型使用了不同表达 |

若模型把降息写成加息，或将尚未发生的预测写成已发生的事实，则不能视为正确匹配。

## 如何理解成绩

| 指标 | 回答的问题 |
| --- | --- |
| Precision | 模型输出的锚点中，有多少与参考答案匹配？ |
| Recall | 参考答案中的锚点，有多少被模型识别？ |
| F1 | 模型在识别准确性与完整性之间取得怎样的综合表现？ |

评分衡量模型输出与现有参考标注的语义一致性。参考中的遗漏、重叠或复合描述可能影响结果。裁判模型的匹配可靠性也需要通过独立人工判断验证。

## 进一步阅读

- [任务说明](docs/macro-task.md)
- [评测流程与指标](docs/evaluation.md)
- [语义匹配规则及判例](docs/matching-rules.md)
- [被测模型任务提示词](prompts/macro-extraction.md)
- [Qwen3.5-4B 裁判提示词](prompts/macro-judge.md)
- [评测可靠性验证](docs/judge-validation.md)
