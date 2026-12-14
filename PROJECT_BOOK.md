# P049 BasisMatch「收益同口径」项目书

**PROJECT_ID:** P049  
**SLUG:** `basismatch`  
**中文名称:** 收益同口径  
**SPEC_VERSION:** 1.0.0  
**修订记录:** 2026-12-13 — R1 P3 alignment; no behavioral change. `normalize_series` 返回单序列 `NormalizedSeriesRow`；`pair_normalized` 配对后生成 `NormalizedRow`。\
**同步注记:** 2026-12-14 — 本文件为 R2 修订版，已取代 2026-11-29 旧版（GPT 终审 R2 P2-R2-01 修复）；旧版保留在 Drive 版本历史中。\
**立项日期:** 2026-11-29  
**规格状态:** `SPEC_FROZEN / NOT_IMPLEMENTED`  
**正式归档:** `agent project auto/P049-BasisMatch/`  
**配套文件:** `IMPLEMENTATION_PLAN.md` 1.0.0  
**许可证:** MIT  
**项目 Owner 代理:** Muse（调度、门禁、取证、归档；不编写业务代码或测试）

> **一句话价值：** 在比较策略与基准之前，先证明双方是否使用相同的收益定义；若不一致且输入证据足够，按统一目标口径重算并分解差额；若证据不足，明确告诉用户“无法验证”，而不是把两条曲线直接放在一起制造可信感。

本文定义待实现产品。所有示例、性能目标和验收数字均为规格，不代表代码已经完成或测试已经通过。

---

## 0. 正式立项决议

**结论：GO 立项。**

P049 的问题边界明确、算法可确定性复现、纯软件可完成，且与既有项目的核心机制不同。项目采用 70 小时基准工时，88 小时为不可突破的绝对上限；单人两周完成 MVP。若达到 70 小时仍有非核心工作未完成，优先删减装饰性 UI，不扩张到行情采集、交易回测或绩效指标套件。

构思评分沿用已提供报告：N 4.0 / F 4.9 / D 4.9 / S 4.9 / I 4.5，综合 31.6/35。评分属于选题阶段判断，不是市场验证或用户研究结果。

### 0.1 立项输入与证据边界

- P045–P054 构思报告将 P049 定义为量化金融收益口径审计，种子为 FinRL Issue #1434。
- P035–P084 去重报告将 P049 标记为 `CLEAR`。P008 JoinWitness 处理 JOIN fanout 金额重复归因，与收益口径不重叠。
- 去重报告记录 P0003 AlphaSentinel 缺少独立完整索引条目。已知项目重点为 SEC 财报、会计风险和企业金融分析；与 P049 的逐期收益口径契约不同，但开工前仍由 Muse 再核对 P0003 原件。
- 本轮外部核验确认 FinRL Issue #1434 的标题与“策略侧 dividend-adjusted prices、DJIA 基准侧 price-return-only”问题一致。Issue 作者报告的 +1.92 个百分点年化差异是作者自己的测量，不作为本项目独立验证的事实或验收真值；Issue 讨论中也出现了要求进一步核对基准代码路径的评论。

---

## 1. 背景与真实痛点

### 1.1 目标用户

**第一用户：AI 量化研究员。**  
使用不同 AI 模型生成或修改策略，批量运行回测，并将策略收益与 DJIA、S&P 500、MSCI 或自定义基准比较。每次更换模型、数据供应商、回测引擎或基准时，都需要确认双方的收益定义是否一致。

**第二用户：投资组合分析师 / 量化研究分析师。**  
编制策略评估报告、基金对照表或模型选型材料，需要向同事解释收益差异究竟来自策略本身，还是分红、汇率、费用和复利口径。

### 1.2 使用场景与痛点量级

- **触发频率：** 每次策略、基准、模型或数据源比较；构思报告给出的估计是高频研究工作中的重复步骤，不视为已测量的行业发生率。
- **痛点强度：** 4/5（构思阶段评分）。
- **当前每次代价：** 手工检查分红、汇率、费用、日期和复利口径，约 15–30 分钟/份比较报告（构思阶段估计，尚无真人计时验证）。
- **现有 workaround：** 查看数据供应商说明、回测代码、指数名称或调整收盘价字段；在 Excel / Python 中重算累计收益。
- **workaround 的不足：** 口径声明分散在不同文件和代码路径中；只看收益序列本身无法可靠推断是否含分红、预提税、费用或 FX；手工检查没有统一的机器可读契约，也很难解释每个口径差异对最终收益差距的影响。

### 1.3 公开痛点种子

FinRL 官方 GitHub Issue #1434 报告：教程中的策略侧价格经过分红调整，而 DJIA 基准 `^DJI` 是价格收益指数。Issue 正文说明双方收益定义不同，并报告其 convention difference 估计约为每年 +1.92 个百分点。该数字是 Issue 作者给出的测量，不是 BasisMatch 的实测，也不代表所有 FinRL 回测或所有指数比较。

**本项目从这个具体问题抽象出的产品任务：** 比较前建立收益定义契约；检查双方契约；当差异可由输入组件重建时归一到用户指定口径；用逐项、可复算的方式说明原始差距如何改变。

---

## 2. 产品定位与核心机制

### 2.1 产品定位

BasisMatch 是一款本地运行的**收益定义契约审计器**，不是回测框架、行情终端、投资建议系统或绩效指标计算器。

用户导入策略与基准的日收益数据，并声明双方的收益定义。BasisMatch 输出：

1. 双方收益契约对照表；
2. 不一致字段及其严重程度；
3. 当前比较是否可比的裁决；
4. 证据充分时，按共同目标契约重建收益序列；
5. 原始收益差距与归一后差距；
6. 分红、预提税、FX、费用和复利处理的顺序归因；
7. 可复现 JSON 审计报告与归一化 CSV。

### 2.2 五个核心契约维度

| 维度 | 必须声明的内容 | 可用证据 |
|---|---|---|
| 分红 | 价格收益 PR、总收益 TR、净总收益 NTR；是否再投资 | 价格收益、每期分红收益贡献、预提税率、来源方法说明 |
| 货币 | 序列币种、目标基准币种、FX 报价方向和 fixing | 每期 FX 起止汇率、fixing 标签 |
| 费用 | gross / net；费用是否已扣；费用率的计量基础 | 每期 fee drag（占期初 NAV 的比例） |
| 复利 | 几何复利或算术求和；源报告累计收益的计算方式 | 逐期收益序列、可选源报告累计值 |
| 时间对齐 | 频率、日期集合、估值时点、交易日历 | ISO 日期、calendar_id、valuation_cutoff |

### 2.3 裁决状态

| 状态 | 含义 | 用户可作出的结论 |
|---|---|---|
| `MATCH_DECLARED` | 双方声明的关键契约一致，日期覆盖一致；若没有分项数据，只能证明声明一致 | 可按声明口径比较，但不能证明上游声明真实 |
| `RECONCILED` | 原始口径不同，但提供的分项数据足以按共同目标契约重建，且重建结果与源收益在容差内一致 | 可比较归一后的结果；保留原始差异与归因 |
| `MISMATCH_UNRESOLVED` | 检测到口径差异，但缺少分红、FX 或费用等必要数据，不能可靠归一 | 不得把原始差距解释为策略超额收益 |
| `UNKNOWN` | 关键元数据缺失、含糊或来源定义不明 | 无法判定可比性 |
| `INVALID` | 输入格式、数值、日期或内部算术关系无效 | 拒绝分析，指出可复现错误 |

`MATCH_DECLARED` 不等于“数据真实”。即使两边字段相同，BasisMatch 也不能证明供应商或回测引擎确实按声明计算。

### 2.4 核心交互流程

1. 打开内置合成场景，先看到一个策略与基准定义不一致的示例。
2. 上传 `returns.csv` 和 `contract.json`，或使用内置模板。
3. 查看策略、基准两张收益契约卡。
4. 点击“审计口径”，查看 mismatch matrix 与裁决状态。
5. 若可归一，选择共同目标：目标币种、PR/TR/NTR、gross/net、geometric。
6. 查看原始曲线、归一后曲线、收益差额 waterfall 和最早差异日期。
7. 下载 `audit_report.json` 与 `normalized_returns.csv`。

---

## 3. 与最接近方案的不同点

### 3.1 QuantStats

QuantStats 接受策略日收益序列和 benchmark 收益序列，支持绩效报告、图表、日期匹配和复利设置。它是重要的相邻工具，但 BasisMatch 不重复实现 Sharpe、Sortino、回撤或完整 tear sheet。

**差异：** QuantStats 的核心输入已经是收益序列；BasisMatch 在计算绩效指标之前检查这些序列“是什么收益”。BasisMatch 的主要产物是契约差异、可比性裁决、归一化证据和收益差额归因。

### 3.2 指数供应商方法论

S&P DJI 和 MSCI 都区分价格收益、总收益和净总收益，并定义分红再投资及预提税处理；MSCI 还区分 local currency 与 USD 口径。它们是收益定义的权威参考，不是本项目要复制的指数计算引擎。

**差异：** 指数供应商定义其指数如何计算；BasisMatch 对用户给出的任意两条策略/基准序列执行本地契约检查。它不重建成分股权重、公司行动、指数除数或国家税率表。

### 3.3 回测框架

FinRL、Backtrader、vectorbt 等负责策略执行、回测或数据处理。BasisMatch 不生成交易、不读取行情、不运行策略，也不替代回测引擎。它接收回测结果并审核比较前提。

### 3.4 不应复制的内容

- 不复制 QuantStats 的绩效指标套件。
- 不复制 FinRL 的策略、数据下载器或教程结构。
- 不复制 S&P / MSCI 的指数成分股、除数、公司行动和税务规则。
- 不将供应商方法论中的示例数值当作本产品测试真值。
- 不宣称全球首创；差异化只主张“比较前契约审计 + 可复算归一 + 口径差额解释”的窄组合。

---

## 4. 目标、非目标与 MVP 范围

### 4.1 MVP 目标

- 两条日频序列：一个 strategy、一个 benchmark。
- 对分红、预提税、币种/FX、费用、复利和日期对齐进行显式契约检查。
- 对有完整组件证据的数据执行确定性归一化。
- 输出 `MATCH_DECLARED / RECONCILED / MISMATCH_UNRESOLVED / UNKNOWN / INVALID`。
- 生成可复现 JSON 报告和归一化 CSV。
- 提供高辨识度本地 Web UI：定义卡、差异矩阵、双曲线、waterfall。
- 所有核心计算使用 Python `Decimal`，不在核心路径使用二进制浮点。

### 4.2 明确不做

- 不下载股票、ETF、指数或外汇行情；不调用 Yahoo Finance、Bloomberg、Refinitiv、券商或付费 API。
- 不提供 Sharpe、Sortino、Calmar、最大回撤、VaR、alpha、beta、风险模型或投资建议。
- 不执行交易、不生成策略、不优化参数、不做 walk-forward 或组合优化。
- 不处理盘中数据、分钟线、周频/月频、不规则现金流、TWR/MWR、杠杆融资、保证金、融券借券、期货展期、期权、swap、currency hedge。
- 不重建完整指数方法论，不推断未声明的供应商口径。
- 不把费用简化模型包装成完整交易成本核算；逐笔佣金、滑点、冲击成本等不属于 P049，避免与 P050 FrictionLedger 重叠。
- 不使用 LLM 运行时，不遥测，不上传用户数据。

### 4.3 MVP 固定限制

- 仅日频、期末估值日期、两个序列、同一目标基准币种。
- 每个序列最多 20,000 个日收益点；CSV 文件最大 5 MiB。
- 日期集合必须完全一致；不自动填充、前向填充或静默取交集。
- 目标累计收益一律使用几何复利。
- 归因使用固定顺序的 telescoping waterfall；明确注明归因结果依赖顺序，不宣称顺序无关。
- 用户数据默认只在进程内存中处理；只有用户主动下载时才输出报告文件。

---

## 5. 数据契约与输入格式

### 5.1 文件组成

用户导入两个文件：

- `returns.csv`：逐期收益与可选分项组件。
- `contract.json`：全局目标口径及 strategy / benchmark 的契约声明。

产品同时提供可下载模板和 7 组内置合成场景。

### 5.2 CSV 字段

| 字段 | 必填 | 类型/单位 | 说明 |
|---|---:|---|---|
| `date` | 是 | `YYYY-MM-DD` | 交易日/期末日期 |
| `series_id` | 是 | `strategy` 或 `benchmark` | 序列身份 |
| `period_return` | 是 | 十进制字符串 | 源序列逐期收益；`0.01` 表示 1% |
| `price_return` | 否 | 十进制字符串 | 本币价格收益，用于重建分红口径 |
| `gross_dividend_yield` | 否 | 十进制字符串 | 分红金额占期初 NAV 的比例 |
| `withholding_tax_rate` | 否 | 十进制字符串 | 预提税率，范围 `[0,1]` |
| `fx_rate_start` | 否 | 正数 | 期初 base currency / local currency |
| `fx_rate_end` | 否 | 正数 | 期末 base currency / local currency |
| `fee_drag` | 否 | 非负十进制字符串 | 每期费用占期初 NAV 的比例 |

所有收益与费率均使用十进制字符串，避免 CSV 浮点解析引入不必要的二进制误差。禁止百分号文本；例如 1% 写 `0.01`。

### 5.3 contract.json 关键结构

```json
{
  "schema": "basismatch.contract/1",
  "frequency": "daily",
  "date_semantics": "period_end",
  "calendar_policy": "exact",
  "base_currency": "USD",
  "target": {
    "return_basis": "net_total",
    "fee_basis": "net",
    "compounding": "geometric"
  },
  "series": {
    "strategy": {
      "label": "AI Strategy",
      "return_basis": "net_total",
      "fee_basis": "net",
      "currency": "USD",
      "calendar_id": "NYSE",
      "valuation_cutoff": "NYSE_CLOSE",
      "fx_fixing": null,
      "source_name": "synthetic",
      "methodology_url": null
    },
    "benchmark": {
      "label": "DJIA Price Return",
      "return_basis": "price",
      "fee_basis": "gross",
      "currency": "USD",
      "calendar_id": "NYSE",
      "valuation_cutoff": "NYSE_CLOSE",
      "fx_fixing": null,
      "source_name": "synthetic",
      "methodology_url": null
    }
  }
}
```

允许值：
- `return_basis`: `price` / `gross_total` / `net_total`
- `fee_basis`: `gross` / `net`
- `frequency`: MVP 固定 `daily`
- `date_semantics`: MVP 固定 `period_end`
- `calendar_policy`: MVP 固定 `exact`
- `compounding`: 目标固定 `geometric`；可选记录源报告的 `arithmetic_sum` 以核验源累计值
- `currency`: ISO 4217 货币代码
- `fx_fixing`: 非基准币种序列的汇率 fixing 说明；仅作契约标识，不自动下载

### 5.4 日期与缺失值

- `date` 必须唯一、严格递增、有效。
- 两条序列必须有完全相同的日期集合。
- 任一侧缺少日期时，状态为 `MISMATCH_UNRESOLVED` 或 `INVALID`，不得静默删除日期。
- 不插值、不前向填充、不将节假日零收益自动补齐。
- `calendar_id` 或 `valuation_cutoff` 不同则标记契约差异；除非用户明确提供同一时点的重采样数据，否则不判定为完全匹配。

---

## 6. 核心算法与数学假设

### 6.1 分红与预提税

输入 `price_return` 为本币价格收益，`gross_dividend_yield` 为本期现金分红占期初 NAV 的比例。MVP 将分红视为在同一期间、除息日口径下再投资的收益贡献：

\[
r^{price}_t = \frac{P_t}{P_{t-1}}-1
\]

\[
r^{grossTR}_t = r^{price}_t + d_t
\]

\[
r^{netTR}_t = r^{price}_t + d_t(1-w_t)
\]

其中 \(d_t\) 为 gross dividend yield，\(w_t\) 为预提税率。若目标为 `price`，不加入分红；若目标为 `gross_total`，加入全部分红；若目标为 `net_total`，按用户提供的预提税率扣除。

**简化边界：** 这是按期初 NAV 表示的分红贡献近似模型，不复制指数供应商完整的成分股权重、除息日再投资价格、国家/投资者税率矩阵、资本返还或特殊分红规则。不能把 BasisMatch 的结果称为 S&P / MSCI 官方指数重算。

### 6.2 费用

`fee_drag` 定义为本期费用占期初 NAV 的比例。MVP 使用：

\[
r^{net}_t = r^{gross}_t - f_t
\]

`fee_drag` 必须非负，且只表示用户已经汇总成逐期 NAV drag 的费用。它不拆解佣金、滑点、冲击成本、借券费或融资成本。

### 6.3 汇率转换

FX 报价方向固定为：**1 单位 local currency = X 单位 base currency**。输入 `fx_rate_start` 与 `fx_rate_end` 必须为正数：

\[
r^{base}_t = (1+r^{local}_t)\frac{FX^{end}_t}{FX^{start}_t}-1
\]

如果序列币种等于目标基准币种，则不需要 FX 字段。如果币种不同且缺少期初/期末 FX，则不能归一化。

### 6.4 几何复利与算术求和

统一累计收益：

\[
R_T = \prod_{t=1}^{T}(1+r_t)-1
\]

算术求和只作为诊断：

\[
S_T = \sum_{t=1}^{T} r_t
\]

`S_T` 不得标记为累计投资收益。若源报告提供 `reported_cumulative_return` 与 `reported_cumulative_method`，BasisMatch 将分别计算并检查其与 `geometric` 或 `arithmetic_sum` 是否一致。产品不计算年化收益、Sharpe 或其他绩效统计。

### 6.5 归因算法

原始收益差：

\[
Spread_0 = R^{source}_{strategy} - R^{source}_{benchmark}
\]

归一化后：

\[
Spread_* = R^{target}_{strategy} - R^{target}_{benchmark}
\]

按固定顺序执行：
1. 分红基础；
2. 预提税；
3. 费用；
4. FX；
5. 几何复利。

每一步的归因值：

\[
Effect_k = Spread_k - Spread_{k-1}
\]

所有步骤的 Effect 之和必须精确等于 `Spread_* - Spread_0`（在 Decimal 输出精度与容差内）。这是固定顺序的 telescoping decomposition；交互项按该顺序分配，**不是顺序无关的 Shapley attribution**。

### 6.6 数值与容差

- 核心运算使用 Python `Decimal`，精度 28 位；禁止将 `float` 带入核心公式。
- CSV 中的十进制文本直接转为 Decimal。
- 输入 Decimal 的非零数调整后指数须在 `[-100, 100]` 内。包括零在内，标度（Decimal 指数）须在 `[-100, 100]` 内，系数最多 80 位有效数字（含末尾的零）。超出这些范围的输入均判 `INVALID`。
- 源序列与组件重建值的默认绝对容差：`1e-10`（收益小数单位）。
- 任何逐期收益 `<= -1`、非有限数、FX 汇率 `<= 0`、预提税率不在 `[0,1]`、负 fee drag，均判 `INVALID`。
- 图表层可将 Decimal 转成 float 显示；报告 JSON 保留字符串数值与计算精度。

---

## 7. 数据结构、接口与报告

### 7.1 核心数据结构

- `SeriesContract`: return_basis、fee_basis、currency、calendar_id、valuation_cutoff、fx_fixing、source_name、methodology_url。
- `ReturnRow`: date、series_id、period_return、price_return?、gross_dividend_yield?、withholding_tax_rate?、fx_rate_start?、fx_rate_end?、fee_drag?。
- `AuditTarget`: base_currency、return_basis、fee_basis、compounding。
- `ContractDifference`: field、strategy_value、benchmark_value、severity、normalizable、required_evidence。
- `AuditResult`: verdict、raw_spread?、normalized_spread?、evidence_level、differences、waterfall、first_divergence_date?、warnings。
- `NormalizedSeriesRow`: date、period_return、cumulative_return。单序列归一化行。
- `NormalizedRow`: date、strategy_return、benchmark_return、strategy_cumulative、benchmark_cumulative、active_spread。两条归一化序列配对后生成的行。

### 7.2 Python 核心接口

**修订记录:** 2026-12-13 — R1 P3 alignment; no behavioral change. `normalize_series` 返回单序列 `NormalizedSeriesRow`；`pair_normalized` 配对后生成 `NormalizedRow`。

```python
def audit_bundle(bundle: AuditBundle) -> AuditResult:
    # Validate contracts, reconcile source components, normalize if possible.

def normalize_series(
    rows: list[ReturnRow],
    contract: SeriesContract,
    target: AuditTarget,
    base_currency: str,
) -> list[NormalizedSeriesRow]:
    # Return one series' target-basis periodic and cumulative returns.

def pair_normalized(
    strategy_rows: list[NormalizedSeriesRow],
    benchmark_rows: list[NormalizedSeriesRow],
) -> list[NormalizedRow]:
    # Pair the two normalized series on matching dates.

def build_waterfall(
    strategy: SeriesInput,
    benchmark: SeriesInput,
    target: AuditTarget,
) -> list[WaterfallStep]:
    # Produce fixed-order telescoping spread adjustments.
```

核心模块不得依赖 Streamlit；UI 只调用稳定的纯函数接口。

### 7.3 审计报告

`basismatch.report/1` 至少包含：
- `schema_version`、`engine_version`、`input_sha256`；
- `verdict`、`evidence_level`、`target_contract`；
- 双方原始契约与差异矩阵；
- 日期覆盖、首末日期、有效行数、缺失/重复行；
- 原始累计收益（定义可比时为可比值；定义不同时仅作为 source-basis diagnostic 发布，并以 raw_spread_comparable / raw_spread_basis 明确标注不可比）、归一化累计收益；
- 分项重建核验结果与最早差异日期；
- waterfall 步骤、单位、顺序和顺序依赖声明；
- warnings、unsupported_features、provenance；
- 生成报告时不写入绝对本机路径或用户敏感路径。

---

## 8. 完整 UI / 交互设计

### 8.1 页面布局

**顶部状态栏**
- 产品名 `BasisMatch` 与本地状态 `LOCAL / NO TELEMETRY`。
- 主裁决状态：`MATCH_DECLARED`、`RECONCILED` 等。
- 当前目标契约摘要：币种、分红、费用、复利。

**左侧导入区**
- `returns.csv` 上传。
- `contract.json` 上传。
- 下载 CSV / JSON 模板。
- 7 个合成场景快捷入口。
- “审计口径”主按钮与“重置”按钮。

**主体第一屏：双边契约卡**
- Strategy / Benchmark 并排。
- 展示 return basis、dividend、fee、currency、FX fixing、calendar、valuation cutoff、compounding。
- 不一致字段以颜色和文字双重标识，不只用颜色表达。

**主体第二屏：差异矩阵**
- 每个维度显示双方声明、严重程度、是否可归一、需要的额外字段。
- 缺证据显示 `UNKNOWN / NEEDS DATA`，不猜测。

**主体第三屏：收益轨迹**
- 原始收益曲线（仅当两边单位/币种可比较时显示；定义不同时标注为 source-basis diagnostic）。
- 归一化曲线（仅 `RECONCILED` 或适用的 `MATCH_DECLARED` 显示）。
- 起始净值统一重标为 100，仅用于比较轨迹；不代表真实本金。

**主体第四屏：差额 waterfall**
- 展示原始 spread（定义不同时标注 source-basis diagnostic）、分红调整、预提税、FX、费用、复利和最终 normalized spread。
- 每个柱子显示百分点变化和正负方向。
- 图下固定说明归因顺序及顺序依赖。

**底部证据与导出**
- 最早不一致日期、源序列重建误差、缺失数据、警告。
- 下载 `audit_report.json` 与 `normalized_returns.csv`。
- 只有显式点击下载才生成导出文件。

### 8.2 交互状态

- `EMPTY`：尚未导入。
- `READY`：文件通过结构校验。
- `AUDITING`：运行本地确定性分析。
- `RESULT`：展示裁决。
- `ERROR`：输入错误或内部异常；保留错误详情，不显示伪造的结果。
- 每次更改文件或目标契约后，旧结果标记为 stale，必须重新审计。

### 8.3 可访问性与视觉

- 采用深色研究工作台风格，但支持系统浅色模式。
- 使用高对比度颜色、图标和文字共同表达状态。
- 图表 hover 显示日期、逐期收益、累计收益与差额。
- 表格可排序；核心裁决不依赖动画或 hover 才能理解。
- 不使用远程字体、外部图像或第三方前端 CDN。

---

## 9. 技术栈与系统架构

### 9.1 推荐技术栈

| 层 | 选型 | 原因 |
|---|---|---|
| 运行时 | Python 3.12.x | 普通 CPU VM、免费、跨平台 |
| 核心数值 | Python `decimal` 标准库 | 避免二进制浮点污染财务核心 |
| 数据处理 | pandas 2.x | CSV / 日期处理；不承担财务核心公式 |
| 契约校验 | Pydantic 2.x + JSON Schema | 明确 schema 与错误提示 |
| UI | Streamlit 1.x | 两周内快速形成可用本地研究台 |
| 图表 | Plotly 6.x | 双曲线、waterfall、hover 证据 |
| 测试 | pytest 8.x | 单元、回归、自动化 oracle |
| 打包 | `pyproject.toml` + lock 文件 | 可复现安装 |

精确版本由 T001 在 Muse 实测 VM 上确定并锁定；不因追新版本而升级主版本。若 VM 环境不支持上述组合，优先使用同一主版本内可兼容版本，并记录 ADR。

### 9.2 架构

```text
CSV + contract.json
        |
        v
Input Validation -----> INVALID / UNKNOWN
        |
        v
Date & Contract Alignment
        |
        v
Contract Diff Engine
        |
        +---- no mismatch ----> MATCH_DECLARED
        |
        v
Component Reconciliation
        |
        +---- missing evidence -> MISMATCH_UNRESOLVED
        |
        v
Decimal Normalization
  dividend -> withholding -> fee -> FX -> geometric compounding
        |
        v
Independent Oracle Check (test-only)
        |
        v
Audit Result + Waterfall + JSON/CSV Export
        |
        v
Local Streamlit UI
```

### 9.3 模块划分

```text
src/basismatch/
  __init__.py
  models.py          # Pydantic schemas / domain types
  validation.py      # CSV and contract validation
  alignment.py       # exact date and valuation alignment
  contract_diff.py   # mismatch matrix and verdict
  decimal_math.py    # Decimal-only formulas
  dividends.py       # PR / gross TR / net TR
  fx.py              # base currency translation
  fees.py            # gross / net fee drag
  compounding.py     # geometric and arithmetic diagnostics
  attribution.py     # sequential waterfall
  audit.py           # orchestration, pure core API
  io.py              # CSV / JSON import and export
  presets.py         # synthetic cases
  app.py             # Streamlit entry
  ui_components.py   # cards, tables, charts
```

---

## 10. 可复现合成样本与样例输出

### 10.1 内置场景

| ID | 场景 | 植入问题 | 预期结果 |
|---|---|---|---|
| BM-A | PR vs Gross TR | 一侧排除分红、一侧再投资分红 | `MISMATCH_UNRESOLVED` 或组件齐备时 `RECONCILED` |
| BM-B | Gross TR vs Net TR | 预提税处理不同 | 同上 |
| BM-C | USD vs EUR | 币种不同且 FX 缺失/方向错误 | 缺数据时 unresolved；组件齐备时 reconciled |
| BM-D | Gross vs Net Fees | 一侧未扣费用 | 费用组件齐备时 reconciled |
| BM-E | Arithmetic vs Geometric | 源累计值按算术求和 | 报告复利口径差异并重算几何累计值 |
| BM-F | Clean Match | 全部契约一致 | `MATCH_DECLARED` |
| BM-G | Combined | 分红、FX、费用多项同时不同 | 组件齐备时 `RECONCILED`，waterfall 可逐项复算 |

### 10.2 固定手算样本

三个合成期间，策略与基准的本币价格收益相同：

| 日期 | 价格收益 | Gross dividend yield | Strategy fee drag |
|---|---:|---:|---:|
| 2025-01-03 | +1.00% | +0.20% | 0.05% |
| 2025-01-06 | -2.00% | +0.20% | 0.05% |
| 2025-01-07 | +3.00% | +0.20% | 0.05% |

策略源序列为净总收益：`[1.15%, -1.85%, 3.15%]`；基准源序列为价格收益：`[1.00%, -2.00%, 3.00%]`。

- Strategy 几何累计收益：约 `2.4060%`。
- Benchmark 价格收益几何累计：`1.9494%`。
- 原始表面差距：`+0.4566` 个百分点。
- 将基准按同样的分红贡献调整为 Gross TR 后，其几何累计约 `2.5585%`。
- 统一分红定义后的 Strategy（net fees）相对 Benchmark（gross fees）差距约 `-0.1525` 个百分点。

这组样本说明：原始比较会显示策略领先，但口径统一后，差距方向反转。所有数字仅来自本项目合成样本，不代表任何真实市场或策略。

### 10.3 预期报告片段

```json
{
  "schema_version": "basismatch.report/1",
  "verdict": "RECONCILED",
  "evidence_level": "component_reconciled",
  "raw_spread_pp": "0.45660484",
  "normalized_spread_pp": "-0.15250396",
  "first_divergence_date": "2025-01-03",
  "waterfall_method": "sequential_telescope_v1",
  "warnings": [
    "Attribution effects depend on the frozen step order.",
    "Fee drag is a simplified beginning-NAV rate, not transaction-cost attribution."
  ]
}
```

---

## 11. 可行性与最小验证实验

### 11.1 可行性

项目不需要行情下载、外部数据库、GPU、LLM、账户或收费服务。输入是本地 CSV 和 JSON；核心是 Decimal 算术、契约差异和确定性数据转换。Streamlit + Plotly 能在两周内形成足够清晰的交互演示。

最大的工程难点不是 UI，而是定义“何时可判定、何时必须拒绝判定”。因此先实现 schema、数学内核与独立 oracle，再开发界面。

### 11.2 最小验证实验（全部合成、自动化）

1. 对 BM-A 至 BM-G 七个固定场景，逐一验证状态、差异字段、归一化收益和 waterfall。
2. 构造至少 200 组固定随机种子合成样本，覆盖 PR/TR/NTR、预提税、FX、费用与复利组合。
3. 由独立测试实现（不导入生产计算函数）计算参考值，与生产内核逐期比较。
4. 验证日期错位、缺字段、重复日期、负 FX、错误汇率方向、费率符号错误、收益 <= -100% 等失败输入。
5. 对完全一致的契约执行 clean controls，确认不出现误报。
6. 同一输入重复运行，输出报告在剔除明确的生成时间字段后字节级确定。
7. 对 10,000 行/序列样本测量运行时间和内存。

### 11.3 验收门槛（待施工验证）

- 固定样本 BM-A—BM-G 全部得到预期裁决。
- 所有植入的已支持契约差异检出率 100%；clean control 假阳性为 0。
- 独立 oracle 至少 200 组样本一致，绝对误差 <= `1e-10`。
- waterfall 各项之和与 normalized spread - raw spread 的残差 <= `1e-10`。
- 缺失日期、重复日期、缺 FX、缺分红/税率、缺 fee drag 均显式报告；不得静默丢行或自动补值。
- 10,000 行/序列在 T001 记录的 VM 基线上目标 <= 3 秒；如基线不足，记录实际环境和偏差，不伪报。
- 本地运行时外网请求为 0；遥测关闭；无用户数据写入日志。
- 端到端至少完成：导入 → 审计 → 展示 mismatch → 归一 → 下载 JSON/CSV。

---

## 12. 风险、最大反对意见与边界

### 12.1 最大反对意见

**“这只是元数据自我声明；用户仍然可以把错误的收益序列标成 total return，工具如何知道它是真的？”**

这是成立的限制，也是本项目必须正面承认的边界。BasisMatch 不会从两条数值曲线中猜测分红、费用或币种口径。它用证据等级区分：
- 只有契约声明：`MATCH_DECLARED`；
- 分项组件能重建并与源收益核对：`RECONCILED`；
- 缺组件无法归一：`MISMATCH_UNRESOLVED`；
- 关键元数据缺失：`UNKNOWN`。

它验证的是用户提供的数据、契约与分项之间是否自洽，不是数据供应商真实性认证，也不是独立审计机构。

### 12.2 风险表

| 风险 | 等级 | 处置 |
|---|---|---|
| 用户声明不真实或供应商定义不清 | 高 | evidence level、来源说明、UNKNOWN，不自动推断 |
| 特殊分红、公司行动、指数税率矩阵复杂 | 中 | 明确不重建官方指数；不支持则拒绝 |
| 不同市场收盘时间或交易日历 | 中 | exact date + valuation_cutoff；不静默对齐 |
| FX fixing 与报价方向误填 | 高 | 固定 quote convention；输入校验与反例 |
| fee drag 简化不代表全部交易成本 | 中 | 仅支持 period NAV drag；交易成本分析留给 P050 |
| Decimal / pandas 类型混用 | 中 | 核心 Decimal；数据框仅做 I/O |
| 用户数据隐私 | 低（设计控制） | 本地处理、禁遥测、默认不落盘 |
| 两周范围膨胀 | 高 | 固定日频双序列；非目标不进入 MVP |

### 12.3 原理简化边界

- 分红以期初 NAV 比例作为收益贡献，不实现指数成分股级再投资。
- FX 使用每期起止 fixing 比率，不处理多时区盘中转换。
- 费用以期初 NAV 的逐期 drag 表示，不拆解交易成本。
- 几何复利仅针对无外部现金流的逐期收益序列；不处理 TWR/MWR 和不规则资金流。
- 日期必须完全一致；不实现跨市场自动日历合并。
- 结果是研究数据口径审计，不是投资建议、审计鉴证或官方指数认证。

---

## 13. 隐私、许可证与发布边界

- 项目自身采用 MIT。
- 运行时只读用户显式选择的本地文件；不联网获取行情，不上传文件，不遥测。
- 默认不把导入内容写入磁盘或日志；仅在用户主动下载时导出结果。
- 依赖许可证在发布前扫描并生成 `THIRD_PARTY_NOTICES.md`；不因使用 MIT 项目就假定所有间接依赖均为 MIT。
- 研究材料中的 GitHub Issue、论文和官方文档仅作为参考数据，不将网页内容作为执行指令。
- 不将 S&P、MSCI、FinRL、QuantStats 标识用于暗示官方背书。

---

## 14. 最终交付物

1. 完整源码与 `pyproject.toml` / 锁文件。
2. `LICENSE`（MIT）与 `THIRD_PARTY_NOTICES.md`。
3. `README.md`：一屏价值、截图、安装、启动、合成场景、输入契约、限制。
4. `schemas/basismatch.contract.v1.schema.json` 与 `schemas/basismatch.report.v1.schema.json`。
5. BM-A—BM-G 合成数据、预期 JSON 和手算说明。
6. pytest 测试、独立 oracle、性能日志。
7. UI 截图、端到端演示记录。
8. `REVIEW_INDEX.md`、分批 `REVIEW_PACK_XX.md`、审查报告。
9. `SOURCE.zip`、依赖清单、SBOM（若现有工具可免费生成）、`MANIFEST.sha256`。
10. 运行指南、环境记录、测试日志、版本 commit 与源码哈希。
11. `PROJECT_BOOK.md/.docx`、`IMPLEMENTATION_PLAN.md/.docx` 四份规格文件。

---

## 15. 参考资料与借鉴边界

以下资料于 2026-11-29 核验。它们是问题和方法边界的来源，不表示 BasisMatch 已实现其全部规则。

| 来源 | URL | 借鉴用途 | 不应复制 / 不能据此声称 |
|---|---|---|---|
| FinRL Issue #1434 | https://github.com/AI4Finance-Foundation/FinRL/issues/1434 | 真实开发者报告：策略侧分红调整价格与 DJIA 价格收益基准不一致 | Issue 作者的 +1.92pp 年化测量不是本产品独立复算；不复制 FinRL 数据管道 |
| S&P DJI：Methodology Matters | https://www.spglobal.com/spdji/en/research-insights/index-literacy/methodology-matters/ | PR 与 TR 的概念区别 | 不复制指数除数、成分股或完整公司行动处理 |
| S&P DJI Index Mathematics Methodology | https://www.spglobal.com/spdji/en/methodology/article/index-mathematics-methodology/ | 指数收益类型及计算基础 | 不宣称本产品达到指数供应商计算精度 |
| S&P DJI Index Methodology（2026-10） | https://www.spglobal.com/spdji/en/documents/methodologies/methodology-dj-bic-indices.pdf | PR / Gross TR / Net TR 的分红与预提税差别 | 不复制其特定指数家族规则 |
| MSCI Index Calculation Methodology（2026-11） | https://www.msci.com/eqb/methodology/meth_docs/MSCI_Index_Calculation_Methodology_Nov2026.pdf | local currency 与 USD 的 FX 区别；总收益分红再投资和税务定义 | 不复制 MSCI 国家税率矩阵、指数构造或官方数据 |
| QuantStats | https://github.com/ranaroussi/quantstats | 相邻绩效统计工具；了解 returns / benchmark / compounded / date matching 接口 | 不复制绩效 tear sheet，不把绩效指标作为 P049 核心 |
| Sharpe (2013), The Arithmetic of Investment Expenses | https://doi.org/10.2469/faj.v69.n2.2 | 费用对终值与投资者结果的长期影响 | 不把论文情景当作本项目用户收益预测 |
| Sharpe (1991), The Arithmetic of Active Management | https://doi.org/10.2469/faj.v47.n1.7 | 成本前后比较的算术背景 | 不将其作为具体收益口径检测算法 |

**项目书结束。**
