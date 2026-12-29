# 宏观锚点匹配规则 v0.1

## 核心判据

预测与参考指向同一个宏观事件、政策发展、经济市场变化或背景条件，并保留区分该项发展的必要信息，即可匹配。允许同义表达及省略附加影响；不允许实质性冲突。判断限于同一篇文本对应的两个答案列表。

Judge 的输入只有参考与预测。无法判断是否与原文一致的新增细节，不得凭外部知识认定为事实。无参考支持的细节如果改变身份、方向、数量或状态，应拒绝匹配；仅修辞性冗余不影响匹配。此规则评价答案对应关系，不评价现实世界事件是否真实。

## 具体规则

| 情形 | 规则 |
| --- | --- |
| 同义表达与别名 | Fed 与 Federal Reserve、等价动词等可匹配 |
| 宏观状态 | 衰退担忧、美元走强、利率上升也是合法背景 |
| 相同主题 | monetary policy 不足以匹配 China cuts benchmark lending rate |
| 方向与主体 | 加息与降息、Fed 与 ECB 不匹配 |
| 状态 | 拟议、预测、担忧不能改成已实施或已发生 |
| 数值 | 50 bps 与 0.5 percentage points 等价；写错关键数字不匹配 |
| 省略细节 | 同篇能明确识别同一发展时，可省略非关键精确值或业务后果 |
| 关键限定 | 若是区别同篇事件的关键地域、时间或行动，不可省略 |
| 参考宽泛 | 可接受同等具体程度的改写；不能强加参考本身没有的具体度 |
| 预测过宽 | 一个宽泛主题不能覆盖多个具体发展 |
| 部分匹配 | 不给半分。缺失核心信息时记不匹配 |

## 裁判判例

| 参考 | 预测 | 判定 |
| --- | --- | --- |
| Federal Reserve interest rate hikes | Fed raises interest rates | MATCH |
| China cuts benchmark lending rate | China raises its benchmark lending rate | NO MATCH |
| China cuts benchmark lending rate | Chinese monetary policy | NO MATCH |
| rising interest rates | Interest rates are increasing | MATCH |
| recession fears | Concerns about an economic downturn | MATCH |
| recession fears | The economy has entered a recession | NO MATCH |
| Coronavirus to significantly impact Feb traffic | Coronavirus outbreak | MATCH |
| Coronavirus cases spike outside China | Coronavirus outbreak | NO MATCH |
| Covid lockdowns in China | COVID-19 pandemic | NO MATCH |
| Fed expected to hike rates | Fed has raised rates | NO MATCH |
| Fed raises rates by 50 basis points | Fed raises rates by 0.5 percentage points | MATCH |
| Fed raises rates by 50 basis points | Fed raises rates | MATCH，若同篇没有需要区分的不同加息行动 |
| Fed raises rates by 50 basis points | Fed raises rates by 75 basis points | NO MATCH |
| Global macroeconomic uncertainties | Uncertainty about the global economy | MATCH |

## 列表配对

每个参考项和预测项最多匹配一次。重复预测不重复得分。例如一个参考 Fed rate hikes 与两个等价预测，只能得到一个 TP，另一个预测为 FP。不得仅为增加匹配数量而接受过宽答案。

先最大化符合语义规则的一对一匹配数量。存在多种同样有效的配对时，按参考 ID、预测 ID 的数字次序优先选择。程序只检查 ID、唯一性和集合覆盖，不代替 Judge 作金融语义判断。

## 原始参考的重复和复合项目

v0.1 按原始数组中的每个锚点作为一个评分项，不在计分时重写、合并或拆分参考。

- 一个参考同时明确包含加息和缩表时，预测须覆盖两项发展才匹配该项。只提加息属于部分覆盖。
- 一个预测合并了两个独立参考，最多与其中一项匹配，并须完整覆盖该项且无冲突。另一项仍可能记 FN。任务提示尽量避免合并不同发展。
- 原始参考出现同义重叠时，一个预测不能多次命中，可能造成额外 FN。

这三个约定能够执行，但无法完全消除原始标注粒度带来的误差。它们是原始参考一致性评分的限制。

## 真实待复核案例

下列行号均从 0 开始。

- 第 1254 行把加息与缩表写在一项中。第 1485 行分别列出加息、缩表与后续政策信号。
- 第 727 行 Annual deficits piling debt faster than economy 与 Public debt growing faster than total economy 有语义重叠。
- 第 1603 行存在 wobbly economy、recessionary tremors、global economy keeps sliding、upcoming storm 等相近或模糊表述。
- 第 501 行共有 23 项，涉及疫情不同发展及其他政策和地缘事件，不能统一压缩成一个疫情标签。

正式发布前应对这些类型建立固定复核集。可选择继续公开原始口径及其限制，或另发布固定评分单元映射。两种版本不能混用分数，也不能让 Judge 在每次调用中临时修订参考。
