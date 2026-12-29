# 宏观锚点的语义匹配

宏观背景可以有多种表达方式。评分允许模型使用与参考答案不同的措辞，只要两者识别了同一个事件或背景变化，并保留区分该项发展的必要信息。

## 什么样的答案可以匹配

| 参考答案 | 模型答案 | 判断 |
| --- | --- | --- |
| Federal Reserve interest rate hikes | Fed raises interest rates | 匹配，同义表达 |
| rising interest rates | Interest rates are increasing | 匹配，背景变化一致 |
| recession fears | Concerns about an economic downturn | 匹配，担忧状态一致 |
| Global macroeconomic uncertainties | Uncertainty about the global economy | 匹配，背景含义一致 |
| Fed raises rates by 50 basis points | Fed raises rates by 0.5 percentage points | 匹配，数值等价 |

宏观状态和行业趋势也可以构成有效锚点，不要求每个答案都包含专有事件名称。

## 什么样的答案不能匹配

| 参考答案 | 模型答案 | 原因 |
| --- | --- | --- |
| China cuts benchmark lending rate | China raises its benchmark lending rate | 方向相反 |
| Federal Reserve interest rate hikes | ECB raises interest rates | 主体不同 |
| China cuts benchmark lending rate | Chinese monetary policy | 只有宽泛主题 |
| recession fears | The economy has entered a recession | 将担忧写成已发生 |
| Fed expected to hike rates | Fed has raised rates | 改变事件状态 |
| Fed raises rates by 50 basis points | Fed raises rates by 75 basis points | 明确数值冲突 |

## 如何处理不同详略程度

附带的企业影响通常可以省略。例如，参考为 Coronavirus to significantly impact Feb traffic，模型回答 Coronavirus outbreak，可以视为识别了同一外部冲击。

但若参考为 Coronavirus cases spike outside China，模型仅回答 Coronavirus outbreak，则遗漏了“境外病例激增”这一具体发展，不能匹配。疫情本身与疫情封控措施也应区分。

同一篇文本内仍能明确识别同一发展时，可省略非关键数值；主动给出与参考冲突的数值则不能匹配。时间、地域或政策动作是区分同篇不同事件的关键时，应当保留。

## 如何处理多个锚点

每个预测和参考最多匹配一次。一个参考只有一次得分机会，模型重复输出同义描述时，额外项目计入未匹配预测。部分覆盖不计半分。

现有参考中，有的项目把多个发展合并描述，有的项目分别列出。当前口径按原始参考项目进行一对一匹配。复合参考须得到完整覆盖；一个复合预测最多匹配一个参考。该约定可能影响拆分方式不同的正确答案，是解释结果时需要考虑的参考粒度限制。

参考中的同义重叠也可能增加遗漏计数。今后如修订参考评分单元，应发布统一版本，并让所有模型按同一口径重新评测。

## 自动裁判

上述规则用于指导本地 Qwen3.5-4B。完整的 [裁判提示词](../prompts/macro-judge.md) 与规则配套公开，裁判可靠性通过人工判断对照验证。
