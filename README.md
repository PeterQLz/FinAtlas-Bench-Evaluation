# FinAtlas-Bench Macro Event Anchor Extraction Task

FinAtlas-Bench 为金融文本提供宏观背景、风险暴露、因果关系、实体关系和措辞差异五个维度的标注。除用于分类的离散标签外，数据集还包含宏观事件锚点、风险来源及因果路径等文本描述。这些描述支持对模型的金融语义理解与抽取能力进行更细致的评测。

本仓库提供开放文本字段的评测任务、流程和运行脚本。被测模型通过 API 生成答案，本地 Qwen3.5-4B 负责语义匹配与评分。当前提供第一个任务——**宏观背景识别（Macroeconomic Context Identification）**，并报告两个模型的初步评测结果。裁判的语义匹配可靠性尚待人工对照验证。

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
    B --> C["被测模型 API 识别宏观背景"]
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

## 初步评测结果

本轮在 **MiniMax-M3.1-Flash** 和 **DeepSeek-Flash** 两个模型上测试宏观事件锚点抽取任务。两者均通过 MiniMax 的 OpenAI 兼容接口（https://api.minimax.io/v1）调用，使用同一版本 FinAtlas-Bench 的全部 2,000 条文本、相同任务提示词和输入字段。

测试参数如下：

- **被测模型推理：** reasoning_effort=low；max_completion_tokens=4096，预算包括思考与最终回答；temperature 和 top_p 未显式设置，采用各自服务默认值。只保存和评价最终回答，参考答案不提供给被测模型。
- **本地裁判：** Qwen3.5-4B；单卡 CUDA、BF16；使用官方聊天模板，关闭思考；temperature=0，贪心生成；seed=42；输入上限 32,768 tokens，输出上限 4,096 tokens；逐条评分，超长输入不截断。
- **计分规则：** 根据裁判给出的语义对应边，由程序求最大一对一匹配并计算未匹配项；全部锚点等权，汇总 TP、FP、FN 后计算事件级 Micro Precision、Recall 和 F1，confidence 不参与加权。后处理版本为 maximum-one-to-one-v2。

下表和柱状图均以百分数展示，保留两位小数。

| 被测模型 | Precision (%) | Recall (%) | F1 (%) |
| --- | ---: | ---: | ---: |
| MiniMax-M3.1-Flash | 28.02 | 76.57 | 41.03 |
| DeepSeek-Flash | 29.26 | 78.21 | 42.59 |

![Macro event anchor extraction: Precision, Recall and F1](results/macro_event_prf.png)

MiniMax-M3.1-Flash 排除 3 条未解决的裁判失败样本，有效样本为 1,997 条；DeepSeek-Flash 排除 4 条，有效样本为 1,996 条。排除项不计入 TP、FP、FN。两组排除名单尚未统一，因此结果为各自有效子集上的描述性比较，尚未经过共同样本集重算或独立人工裁判验证。

数值记录见 [results.json](results/results.json)，柱状图另提供 [SVG 版本](results/macro_event_prf.svg)。

## 运行方式

使用 Python 3.10 或更新版本。被测模型通过 API 调用，推理阶段不需要本地 GPU。评分阶段会在本地加载 Qwen3.5-4B，建议在有 GPU 的独立环境中运行，并先安装与显卡和驱动匹配的 PyTorch。

```bash
git clone https://github.com/PeterQLz/FinAtlas-Bench-Evaluation.git
cd FinAtlas-Bench-Evaluation
python -m pip install -r requirement.txt
```

仓库目前为私有，需要有仓库访问权限。三个运行文件分别为 requirement.txt、inference.py 和 evalutaion.py，评分文件名保留此拼写。评分脚本会导入 inference.py 的公共函数，请保留两份脚本及 prompts 目录。

### MiniMax 示例：先运行 10 条

先设置 API Key。Linux / macOS：

```bash
export MINIMAX_API_KEY="YOUR_API_KEY"
```

Windows PowerShell：

```powershell
$env:MINIMAX_API_KEY = "YOUR_API_KEY"
```

然后生成答案，并使用本地裁判评分：

```bash
python inference.py --base-url https://api.minimax.io --model MiniMax-M3.1-Flash --limit 10 --output-dir outputs/minimax_smoke
python evalutaion.py --predictions outputs/minimax_smoke/predictions.jsonl --output-dir outputs/minimax_smoke_eval
```

MiniMax 的官方模型标识为 **MiniMax-M3.1-Flash**。根地址 https://api.minimax.io 会自动补为 https://api.minimax.io/v1，脚本调用其 Chat Completions 接口。也可以直接输入带 /v1 的地址。接口参数以 [MiniMax 官方文档](https://platform.minimax.io/docs/api-reference/text-openai-api) 为准。

首次运行自动下载固定版本的公开 Bench。推理阶段不下载被测模型权重；评分阶段首次下载 Qwen3.5-4B，后续使用缓存。

### 服务地址、模型和 Key 的输入方式

| 参数 | 默认值 | 用途 |
| --- | --- | --- |
| --base-url | https://api.minimax.io/v1 | OpenAI 兼容接口地址，别名 --api-base-url |
| --model | MiniMax-M3.1-Flash | 服务提供的模型标识 |
| --api-key-env | MINIMAX_API_KEY | 从指定环境变量读取 Key |
| --api-key-file | 未指定 | 从单行 UTF-8 文件读取 Key |
| --api-key | 未指定 | 直接输入 Key |

三种 Key 输入方式任选一种。脚本不将 Key 或 Key 文件路径写入运行记录。环境变量和文件方式可避免把 Key 放进命令历史。

```bash
python inference.py --base-url https://api.minimax.io/v1 --model MiniMax-M3.1-Flash --api-key-file /path/to/minimax-key.txt --limit 10 --output-dir outputs/minimax_filekey
```

更换其他 OpenAI 兼容服务时，同时调整地址、模型名和 Key 来源：

```bash
python inference.py --base-url https://your-provider.example/v1 --model YOUR_MODEL --api-key-env YOUR_PROVIDER_API_KEY --output-dir outputs/your_model
python evalutaion.py --predictions outputs/your_model/predictions.jsonl --output-dir outputs/your_model_eval
```

直接输入 Key 的接口为 `--api-key YOUR_API_KEY`。省略 --limit 即运行全部样本。不同被测模型使用不同输出目录，评分保持相同裁判和配置。此接口面向 OpenAI 兼容服务，其他协议需要适配。

### 生成预算与服务兼容

| 参数 | 默认值 | 用途 |
| --- | --- | --- |
| --max-completion-tokens | 4096 | 每篇回答的总输出预算，包括思考 tokens；别名 --max-new-tokens |
| --reasoning-effort | MiniMax 为 low；其他服务不发送 | 调整服务支持的思考强度 |
| --temperature / --top-p | 不发送 | 使用服务默认值；可按服务约束显式指定 |
| --token-limit-field | max_completion_tokens | 旧接口可改为 max_tokens |
| --timeout | 180 | 单次请求超时秒数 |
| --api-retries | 2 | 临时连接错误、限流及服务器错误的重试次数 |
| --max-input-chars | 0 | 可选输入字符上限；0 不设限，超限报错，不截断 |
| --api-profile | auto | 官方 MiniMax 地址采用 MiniMax 参数，其他地址采用通用参数 |

MiniMax-M3.1-Flash 必须开启思考。脚本将其思考强度设为 low，温度及 top-p 留给服务默认值（分别为 1 和 0.95）。该模型不使用关闭思考或 JSON mode 参数，最终答案的 JSON 格式由提示词要求并在本地检查。脚本只保存最终回答和用量，不保存思考内容。4096 是总预算而非保证足够的长度，应先检查 10 条试跑中的截断和格式失败，再决定是否调整预算。

通用服务默认不发送 reasoning_effort、temperature 和 top_p，可通过对应参数指定。经过代理使用 MiniMax 时可加 --api-profile minimax。不同服务的模型约束可能不同，请按接口文档调整；脚本不会因参数错误自动改写请求或重试生成格式错误的答案。临时故障重试可能增加请求量，summary.json 汇总已成功保存样本的请求尝试数及已知 token 用量，不替代服务账单。

### 本地数据和裁判参数

```bash
python inference.py --data /path/to/FinAtlas_Bench.parquet --api-key-file /path/to/minimax-key.txt --output-dir outputs/minimax
python evalutaion.py --data /path/to/FinAtlas_Bench.parquet --predictions outputs/minimax/predictions.jsonl --judge-model /path/to/Qwen3.5-4B --device cuda:0 --dtype bfloat16 --output-dir outputs/minimax_eval
```

--judge-model 可以指定 Hugging Face 模型 ID 或本地目录，默认 Qwen/Qwen3.5-4B。改用其他裁判会改变评测口径，应单独标注。裁判默认关闭思考、使用贪心生成，输入上限为 32768 tokens、输出预算为 4096 tokens。超长输入会报错，不截断。可用 --device、--dtype、--max-input-tokens、--max-new-tokens 等参数调整本地评分，完整参数见 `python evalutaion.py --help`。

评分脚本逐篇处理，支持官方 Qwen3.5 文本推理架构。评分完整离线运行时，提供本地数据与本地裁判路径并加入 --offline。inference.py 的 --offline 仅限制数据读取使用本地或缓存，模型作答仍需访问 API。

### 结果、续跑和数据检查

inference.py 保存 predictions.jsonl、run.json 和完成状态 summary.json。记录包括 API 地址、生成参数、服务返回的模型标识、响应 ID 及 token 用量。API 模型可能在服务端更新，因此这些记录不能保证服务行为始终一致。evalutaion.py 保存裁判匹配 judgments.jsonl、逐篇计数 per_sample.json 和最终 metrics.json。P/R/F1 使用 0—1 的数值。使用 --limit 运行的结果明确标注为 subset。

中断后，在原命令末尾加入 --resume 即可继续，已完成的样本会被复用。不得同时向同一输出目录运行多个进程。更换服务、模型、生成参数或样本范围时使用新目录；更换 Key 不改变评测配置。

```bash
python inference.py --output-dir outputs/minimax --resume
python evalutaion.py --predictions outputs/minimax/predictions.jsonl --output-dir outputs/minimax_eval --resume
```

上例使用默认 MiniMax 配置。若原命令指定了其他参数，续跑时需保留。

在不调用被测模型 API 的情况下检查数据、提示词和预测，或重新汇总已完成的裁判结果：

```bash
python inference.py --prepare-only --output-dir outputs/check
python evalutaion.py --predictions outputs/minimax/predictions.jsonl --output-dir outputs/minimax_eval --prepare-only
python evalutaion.py --predictions outputs/minimax/predictions.jsonl --output-dir outputs/minimax_eval --score-only
```

--prepare-only 不需要 API Key，也不加载模型；缺少缓存时仍可能下载 Bench。--score-only 使用该目录原有的裁判记录及配置，不再加载模型。

预测严格解析为 events 字符串数组，保留重复项。无法解析的模型答案按一个未匹配预测计 FP，其全部参考计 FN，并单独报告格式失败。裁判的格式或 ID 错误会保存并重试；仍失败时不发布最终成绩。匹配是否语义正确仍需独立人工验证。

如果裁判在 matches 中重复使用同一个合法 ID，程序将这些对应关系视为候选边，只从已给出的边中求最大一对一匹配；同分时优先较小的参考编号，再优先较小的预测编号。未匹配项完全由输入 ID 集合与最终匹配计算，裁判返回的未匹配列表不参与计分，避免枚举遗漏或重复导致中断。原始回答保留在 judge_attempts.jsonl，最终指标记录处理规则 maximum-one-to-one-v2。程序不补造语义关系；matches 中的未知 ID、格式错误或损坏的 JSON 会进入待处理流程。续跑可以利用同一运行配置下已保存的可恢复回答，无需重新生成。

单条裁判回答在重试后仍不能解析时，写入 pending_judgments.json，其余样本继续。全库结束后若仍有待处理项，仅保存 partial_progress.json 和 per_sample.partial.json，不发布最终 metrics.json。重跑同一命令会复用成功结果并补跑待处理样本。模型加载失败、显存不足和缓存校验错误仍会停止运行。

## 进一步阅读

- [任务说明](docs/macro-task.md)
- [评测流程与指标](docs/evaluation.md)
- [语义匹配规则及判例](docs/matching-rules.md)
- [被测模型任务提示词](prompts/macro-extraction.md)
- [Qwen3.5-4B 裁判提示词](prompts/macro-judge.md)
- [评测可靠性验证](docs/judge-validation.md)
