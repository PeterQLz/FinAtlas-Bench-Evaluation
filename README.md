# FinAtlas-Bench Macro Event Anchor Extraction Task

本基准测试任务基于 FinAtlas 的宏观背景维度，通过让大语言模型从金融文本中提取具体的宏观背景事件，考察其金融语义理解能力。具体来说，我们利用 FinAtlas-Bench 提供的**2000条**样本评估：**LLMs 抽取的宏观背景事件是否正确？是否会遗漏？是否会误判并多抽？**

e.g.

<table align="center" width="680">
  <thead>
    <tr><th align="left">金融文本 · Text</th></tr>
  </thead>
  <tbody>
    <tr><td>China cut its benchmark lending rate as the coronavirus epidemic weighed on the economy.</td></tr>
  </tbody>
</table>

<p align="center"><strong>↓</strong> &nbsp; 被测 LLM 抽取</p>

<table align="center" width="680">
  <thead>
    <tr><th align="left">抽取出的宏观背景事件</th></tr>
  </thead>
  <tbody>
    <tr><td>1. China cuts benchmark lending rate<br/>2. Coronavirus epidemic impacts economy</td></tr>
  </tbody>
</table>


## 如何评测

```mermaid
flowchart TD
    A["输入 Text"] --> B["被测模型 API \n 生成锚点列表"]
    B --> C["预测答案"]
    D["Macro_Event \n 参考锚点"] --> E["Qwen3.5-4B \n 语义匹配"]
    C --> E
    E --> F["成功匹配 TP"]
    E --> G["未匹配预测 FP"]
    E --> H["未匹配参考 FN"]
    F --> I["跨样本汇总"]
    G --> I
    H --> I
    I --> J["Precision、Recall、F1"]
```

1. **模型作答。** 向被测模型提供金融文本、时间戳及统一任务说明，由模型输出宏观背景锚点列表。
2. **语义匹配。** 将预测锚点与同篇文本的参考锚点交给本地 Qwen3.5-4B。**由于模型答案与已有标注可能措辞不同但含义相同，我们引入 Qwen3.5-4B 作为语义匹配模型，判断预测答案和参考答案两种描述是否指向同一事件。**
3. **统计结果。** 每个预测和参考最多匹配一次。成功对应的项目计为正确识别，未对应的预测计为额外预测，未被覆盖的参考计为遗漏。
4. **计算指标。** 汇总全部样本的匹配结果，计算不加权的 Precision、Recall 和 F1。

## 测试例子

**正例：同义表达可以匹配。**

<table align="center">
  <thead>
    <tr><th align="center">内容</th><th align="center">示例</th></tr>
  </thead>
  <tbody>
    <tr><td align="center">文本讨论的背景</td><td align="center">中国下调基准贷款利率，疫情影响经济</td></tr>
    <tr><td align="center">参考答案</td><td align="center">China cuts benchmark lending rate; Coronavirus epidemic impacts economy</td></tr>
    <tr><td align="center">模型答案</td><td align="center">China lowers its benchmark lending rate; Coronavirus outbreak</td></tr>
    <tr><td align="center">匹配结果</td><td align="center">两个锚点均可匹配，模型使用了不同表达</td></tr>
  </tbody>
</table>

**反例：事件方向错误，不能匹配。**

对于上面同一篇文本，如果模型将降息识别为加息：

<table align="center">
  <thead>
    <tr><th align="center">内容</th><th align="center">示例</th></tr>
  </thead>
  <tbody>
    <tr><td align="center">参考答案</td><td align="center">China cuts benchmark lending rate; Coronavirus epidemic impacts economy</td></tr>
    <tr><td align="center">模型答案</td><td align="center">China raises its benchmark lending rate; Coronavirus outbreak</td></tr>
    <tr><td align="center">匹配结果</td><td align="center">疫情锚点可以匹配；加息与降息方向相反，无法匹配</td></tr>
  </tbody>
</table>

此时 TP=1、FP=1、FN=1，Precision、Recall 和 F1 均为 50%。该例说明，措辞可以不同，但事件的核心含义和变化方向必须一致。

## 如何理解成绩

<table align="center">
  <thead>
    <tr><th align="center">指标</th><th align="center">回答的问题</th></tr>
  </thead>
  <tbody>
    <tr><td align="center">Precision</td><td align="center">模型输出的锚点中，有多少与参考答案匹配？</td></tr>
    <tr><td align="center">Recall</td><td align="center">参考答案中的锚点，有多少被模型识别？</td></tr>
    <tr><td align="center">F1</td><td align="center">模型在识别准确性与完整性之间取得怎样的综合表现？</td></tr>
  </tbody>
</table>


## 评测结果

本样例选用 **MiniMax-M3.1-Flash** 和 **DeepSeek-V4.1-Flash（1214）** 作为两个**被测模型**以测试宏观事件锚点抽取任务，使用同一版本 FinAtlas-Bench 的 2,000 条文本和相同任务提示词。

测试参数如下：

- **被测模型：** 思考强度为 low，总输出预算为 4,096 tokens（包括思考）；temperature 和 top_p 采用各自服务默认值。
- **裁判模型：** 本地 Qwen3.5-4B，使用 BF16、官方聊天模板，关闭思考，贪心生成（temperature=0、seed=42）；输入上限为 32,768 tokens，输出上限为 4,096 tokens。
- **评价指标：** 不加权的事件级 Micro Precision、Recall 和 F1，以百分数展示，保留两位小数。


<table align="center">
  <thead>
    <tr><th align="center">模型</th><th align="center">Precision (%)</th><th align="center">Recall (%)</th><th align="center">F1 (%)</th></tr>
  </thead>
  <tbody>
    <tr><td align="center">MiniMax-M3.1-Flash</td><td align="center">28.02</td><td align="center">76.57</td><td align="center">41.03</td></tr>
    <tr><td align="center">DeepSeek V4.1 Flash（1214）</td><td align="center">29.26</td><td align="center">78.21</td><td align="center">42.59</td></tr>
  </tbody>
</table>

<p align="center">
  <img src="results/macro_event_prf.png" alt="Macro event anchor extraction: Precision, Recall and F1" width="600">
</p>

评测结果表明，两个模型的召回率(Recall)均超过 76%，但精确率(Prec.)均不足 30%，说明模型能够识别大部分宏观背景事件，但在准确界定事件的抽取范围、减少额外抽取方面仍面临较大挑战。其中，DeepSeek 在三项指标上均略优于 MiniMax，F1 高出 1.56 个百分点。

## 脚本与使用

- **inference.py：** 通过 API 调用被测模型，输入金融文本和时间戳，生成宏观事件锚点，保存为 predictions.jsonl。服务地址、模型名称和 API Key 均可自行指定。
- **evaluation.py：** 在本地加载 Qwen3.5-4B，比较模型预测与参考锚点的语义对应关系，计算 Precision、Recall 和 F1，保存为 metrics.json。

### 安装

使用 Python 3.10 或更新版本，并安装适合本机 GPU 的 PyTorch。在仓库目录运行：

```bash
python -m pip install -r requirement.txt
```

### 生成模型答案

以 MiniMax-M3.1-Flash 为例，先设置 Key，再运行推理：

```bash
export MINIMAX_API_KEY="YOUR_API_KEY"

python inference.py \
  --base-url https://api.minimax.io/v1 \
  --model MiniMax-M3.1-Flash \
  --output-dir outputs/minimax
```

更换被测模型时调整 --base-url 和 --model。测试 DeepSeek V4.1 Flash（1214）时，--model 使用 DeepSeek-Flash，并指定另一个输出目录。Key 也可通过 --api-key-file 指定本地文件。

### 计算评分

```bash
python evaluation.py \
  --predictions outputs/minimax/predictions.jsonl \
  --judge-model /path/to/Qwen3.5-4B \
  --output-dir outputs/minimax_eval
```

--judge-model 可填写本地模型目录或 Qwen/Qwen3.5-4B。两个阶段均可通过 --data 指定本地 FinAtlas_Bench.parquet；省略时使用仓库指定的数据版本。完整参数分别见 `python inference.py --help` 和 `python evaluation.py --help`。

## 进一步阅读

- [任务说明](docs/macro-task.md)
- [评测流程与指标](docs/evaluation.md)
- [语义匹配规则及判例](docs/matching-rules.md)
- [被测模型任务提示词](prompts/macro-extraction.md)
- [Qwen3.5-4B 裁判提示词](prompts/macro-judge.md)
- [评测可靠性验证](docs/judge-validation.md)
