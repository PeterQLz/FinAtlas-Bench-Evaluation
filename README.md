# FinAtlas-Bench Macro Event Anchor Extraction Task

FinAtlas-Bench 为金融文本提供宏观背景、风险暴露、因果关系、实体关系和措辞差异五个维度的标注。除用于分类的离散标签外，数据集还包含宏观事件锚点、风险来源及因果路径等文本描述。这些描述支持对模型的金融语义理解与抽取能力进行更细致的评测。

本仓库提供开放文本字段的评测任务、流程和本地运行脚本。当前提供第一个任务——**宏观背景识别（Macroeconomic Context Identification）**。裁判的语义匹配可靠性尚待人工对照验证，当前没有公布正式模型成绩。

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

## 本地运行

使用 Python 3.10 或更新版本。在 GPU 环境中，先安装与显卡和驱动匹配的 PyTorch。推荐使用独立环境，并在仓库目录运行。

```bash
git clone https://github.com/PeterQLz/FinAtlas-Bench-Evaluation.git
cd FinAtlas-Bench-Evaluation
python -m pip install -r requirement.txt
```

仓库目前为私有，需要有仓库访问权限。三个运行文件分别为 requirement.txt、inference.py 和 evalutaion.py，评分文件名保留此拼写。评分脚本会导入 inference.py 的公共函数，请保留两份脚本及 prompts 目录。

### 先运行 10 条

```bash
python inference.py --model Qwen/Qwen3.5-4B --limit 10 --output-dir outputs/qwen35_4b_smoke
python evalutaion.py --predictions outputs/qwen35_4b_smoke/predictions.jsonl --output-dir outputs/qwen35_4b_smoke_eval
```

首次运行自动下载固定版本的公开 Bench 和指定模型。后续使用缓存。也可以提供本地 Bench 文件。

```bash
python inference.py --data /path/to/FinAtlas_Bench.parquet --model /path/to/model --limit 10 --output-dir outputs/local_smoke
python evalutaion.py --data /path/to/FinAtlas_Bench.parquet --predictions outputs/local_smoke/predictions.jsonl --judge-model /path/to/Qwen3.5-4B --output-dir outputs/local_smoke_eval
```

完整离线运行时，提供本地数据和模型路径，并加入 --offline。私有或需要授权的模型请先通过 Hugging Face 的正常方式获得访问权限。

### 全量运行和更换被测模型

```bash
python inference.py --model /path/to/your-model --output-dir outputs/your_model
python evalutaion.py --predictions outputs/your_model/predictions.jsonl --output-dir outputs/your_model_eval
```

--model 可以是 Hugging Face 模型 ID，也可以是本地模型目录。省略 --limit 即运行全部样本。不同被测模型使用不同输出目录，评分使用同一个 Qwen3.5-4B 裁判及同一配置。--judge-model 可指定本地裁判路径；改用其他裁判会改变评测口径，应单独标注。

### 默认参数和调整方式

| 参数 | inference.py 默认值 | 用途 |
| --- | --- | --- |
| --model | Qwen/Qwen3.5-4B | 被测模型 ID 或本地路径 |
| --device | auto | 有 CUDA 时使用 GPU，否则选择可用设备 |
| --dtype | auto | CUDA 优先 BF16，不支持时用 FP16，CPU 使用 FP32 |
| --thinking | off | 对支持此设置的模板关闭思考输出 |
| --temperature | 0 | 贪心生成，减少采样引起的结果变化 |
| --max-input-tokens | 32768 | 输入上限，超长时报错，不截断 |
| --max-new-tokens | 1024 | 预测锚点的生成预算 |
| --seed | 42 | 固定随机种子 |

评分脚本的默认生成预算为 4096 tokens。两个脚本逐篇处理，避免长文本批次带来显存峰值。auto 会选择实际可用的精度和模型加载类，并在运行时打印。

例如，指定第一张 GPU、BF16 和更大的输出预算。

```bash
python inference.py --model /path/to/your-model --device cuda:0 --dtype bfloat16 --max-new-tokens 2048 --max-input-tokens 32768 --temperature 0 --output-dir outputs/your_model_2048
```

输入上限包括聊天模板和任务说明。超出模型自身上下文上限也会报错。调整参数后使用新输出目录，以免混合不同配置的答案。对不支持 BF16 的设备可指定 --dtype float16，CPU 可指定 --device cpu --dtype float32。

脚本根据模型配置自动选择文本模型或图文模型加载类。Qwen3.5 使用官方 ConditionalGeneration 架构处理纯文本。若某个其他模型需要手动指定，可用 --model-class causal 或 --model-class image-text。默认使用官方聊天模板，无模板时使用纯文本任务提示；--prompt-format chat 和 --prompt-format plain 可显式选择。自定义模型代码需要读者主动指定 --trust-remote-code。

正温度会启用采样，可配合 --top-p、--top-k 使用；跨模型比较建议保持相同生成口径。--revision 可指定模型提交版本，实际下载的版本会记入运行记录。

### 结果、续跑和数据检查

inference.py 保存 predictions.jsonl、run.json 和完成状态 summary.json。evalutaion.py 保存裁判匹配 judgments.jsonl、逐篇计数 per_sample.json 和最终 metrics.json。P/R/F1 使用 0—1 的数值。使用 --limit 运行的结果明确标注为 subset。

中断后，在原命令末尾加入 --resume 即可继续，已完成的样本会被复用。不得同时向同一输出目录运行多个进程。

```bash
python inference.py --model /path/to/your-model --output-dir outputs/your_model --resume
python evalutaion.py --predictions outputs/your_model/predictions.jsonl --output-dir outputs/your_model_eval --resume
```

在不加载模型的情况下检查数据和预测，或重新汇总已经完成的裁判结果。

```bash
python inference.py --prepare-only --output-dir outputs/check
python evalutaion.py --predictions outputs/your_model/predictions.jsonl --output-dir outputs/your_model_eval --prepare-only
python evalutaion.py --predictions outputs/your_model/predictions.jsonl --output-dir outputs/your_model_eval --score-only
```

--score-only 使用该目录原有的裁判记录及配置，不再加载模型。--prepare-only 仅检查数据、提示词及预测文件，不验证 GPU 推理或模型上下文长度。

预测严格解析为 events 字符串数组，保留重复项。无法解析的模型答案按一个未匹配预测计 FP，其全部参考计 FN，并单独报告格式失败。裁判的格式或 ID 错误会保存并重试；仍失败时不发布最终成绩。匹配是否语义正确仍需独立人工验证。

## 进一步阅读

- [任务说明](docs/macro-task.md)
- [评测流程与指标](docs/evaluation.md)
- [语义匹配规则及判例](docs/matching-rules.md)
- [被测模型任务提示词](prompts/macro-extraction.md)
- [Qwen3.5-4B 裁判提示词](prompts/macro-judge.md)
- [评测可靠性验证](docs/judge-validation.md)
