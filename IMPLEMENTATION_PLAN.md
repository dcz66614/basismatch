# P049 BasisMatch「收益同口径」实施计划书

**PROJECT_ID:** P049  
**SLUG:** `basismatch`  
**SPEC_VERSION:** 1.0.0  
**修订记录:** 2026-12-13 — R1 P3 alignment; no behavioral change. `normalize_series` 返回单序列 `NormalizedSeriesRow`；`pair_normalized` 配对后生成 `NormalizedRow`。\
**同步注记:** 2026-12-14 — 本文件为 R2 修订版，已取代 2026-11-29 旧版（GPT 终审 R2 P2-R2-01 修复）；旧版保留在 Drive 版本历史中。\
**计划日期:** 2026-11-29  
**计划状态:** `READY_FOR_DISPATCH / NO_CODE_BUILT`  
**权威产品契约:** `PROJECT_BOOK.md` 1.0.0  
**Owner 代理:** Muse（只调度、门禁、核验、归档；不编写业务代码或测试）  
**现金预算:** 0  
**基准工时:** 70 小时  
**绝对工时上限:** 88 小时（未经用户批准不得突破）  
**周期:** 单人两周  
**许可证:** MIT

> 本计划规定施工顺序、接口、任务卡和验收证据。所有 PASS 数字与性能值均为待执行门槛，不代表已运行。每张代码、修复、评审和集成任务卡均在免费模型平台开启全新会话；Muse 不依赖旧聊天暗记忆，也不直接编写业务代码或测试。

---

## 0. 执行总令与不可变决定

### 0.1 工厂硬约束

1. 纯软件；不需要设备、传感器、实验室、GPU 或硬件采购。
2. MIT；现金预算 0；只使用已有虚拟机、已有免费模型平台和免费开源依赖。
3. 本地优先；运行时不联网、不遥测、不上传输入文件。
4. 产品不使用运行时 LLM、收费 API、行情 API 或远程数据源。
5. 全程 0 真人参与；所有功能验证使用合成数据、确定性算法和自动化测试。
6. 单人两周；基准 70 小时；88 小时为绝对上限。达到 70 小时后只允许删减装饰性工作，不允许扩展范围。
7. Muse 是调度员、项目 Owner 代理和质量门禁，不写业务代码、不写测试脚本、不直接实施开发。
8. 每张任务卡一个新会话；构建者与审查者尽量不同模型/独立会话；先验收再合并。
9. 同一文件不得由两个并发任务同时修改；使用独立 worktree 或串行文件所有权。
10. 最终终审在 P049 本立项对话进行；缺证据判 `EVIDENCE_INCOMPLETE`，核心缺陷判 `FAIL`，只有全部核心证据满足才 `PASS`。

### 0.2 冻结的 MVP 决策

- 只支持两个序列：`strategy` 和 `benchmark`。
- 只支持日频、期末日期、完全相同日期集合。
- 支持 `price / gross_total / net_total`、`gross / net`、本币到一个目标基准币种的 FX 转换。
- FX 报价固定为 `base currency per 1 local currency`。
- `fee_drag` 定义为占期初 NAV 的逐期比例。
- 目标累计收益固定几何复利；算术求和只作诊断。
- 核心数学使用 Python `Decimal`；不得用 float 计算财务结果。
- 仅当分项数据足够且重建核对通过时才归一化；缺证据必须输出 `UNKNOWN` 或 `MISMATCH_UNRESOLVED`。
- 不实现行情采集、绩效指标套件、交易成本细项、策略回测或 LLM。
- 内置 BM-A—BM-G 七个合成场景。

### 0.3 任务状态机

`WAITING -> READY -> RUNNING -> VERIFYING -> ACCEPTED`

失败状态：
- `RETRYABLE_FAIL`：任务自身实现或测试可修复，退回同一 TASK_ID 的新修复会话。
- `BLOCKED`：上游契约或环境未满足，暂停下游。
- `REJECTED`：实现偏离冻结规格，丢弃该 worktree，不合并。

不得将 Agent 自报“完成”当作 Muse 验收。每项任务必须附命令、退出码、日志、变更文件列表、commit 和哈希。

---

## 1. 阶段门槛与总排期

| 阶段 | 任务 | 工时 | 退出门槛 |
|---|---|---:|---|
| S0 环境与契约 | T001–T002 | 7h | VM 事实记录、依赖锁、schema 和接口冻结、BM-A—BM-G 原始 fixture 存在 |
| S1 确定性内核 | T003–T007 | 26h | PR/TR/NTR、withholding、FX、fee、compound、waterfall 单测通过 |
| S2 I/O 与独立验证 | T008–T009 | 13h | 独立 oracle 至少 200 组一致；CSV/JSON 导入导出可复现 |
| S3 UI | T010–T011 | 12h | 契约卡、差异矩阵、双曲线、waterfall、导出端到端可用 |
| S4 集成与发布 | T012–T014 | 12h | 完整回归、性能、隐私、独立审查、交付包和审查索引齐全 |
| **合计** | **T001–T014** | **70h** | 可提交 GPT 独立终审 |

### 1.1 依赖图

```mermaid
flowchart TD
  T001[T001 环境与工程骨架] --> T002[T002 Schema / 契约 / 合成样本]
  T002 --> T003[T003 Decimal 核心]
  T003 --> T004[T004 契约差异与裁决]
  T004 --> T005[T005 分红与预提税]
  T004 --> T006[T006 FX 归一]
  T004 --> T007[T007 费用 / 复利 / waterfall]
  T005 --> T008[T008 独立 Oracle 与回归]
  T006 --> T008
  T007 --> T008
  T002 --> T009[T009 CSV / JSON I-O]
  T008 --> T010[T010 Streamlit UI]
  T009 --> T010
  T010 --> T011[T011 图表与交互]
  T011 --> T012[T012 集成 / E2E / 性能]
  T008 --> T012
  T012 --> T013[T013 独立代码审查]
  T013 --> T014[T014 文档 / 打包 / 发布证据]
```

### 1.2 两周建议节奏

| 工作日 | 目标 | 任务 | 当日退出条件 |
|---|---|---|---|
| Day 1 | 环境与契约冻结 | T001、T002 | 版本锁定、schema、接口和合成样本通过 |
| Day 2 | Decimal 基础与裁决 | T003、T004 | 数值基础、日期对齐、裁决状态可测 |
| Day 3 | 分红与税 | T005 | PR/TR/NTR 与 withholding 反例通过 |
| Day 4 | FX 与费用 | T006、T007 | FX 方向、fee drag 和 compounding 通过 |
| Day 5 | 数学独立验证 | T008 | oracle 200 组一致；S1/S2 核心门槛通过 |
| Day 6 | 文件导入导出 | T009 | CSV + contract.json 可导入并生成 JSON/CSV |
| Day 7 | UI 第一屏 | T010 | 上传、契约卡、差异矩阵和状态可用 |
| Day 8 | 可视化 | T011 | 双曲线、waterfall、证据表可用 |
| Day 9 | 集成验证 | T012 | E2E、隐私、性能门槛通过 |
| Day 10 | 审查与发布 | T013、T014 | 独立审查关闭阻断；发布证据完整 |

---

## 2. 环境发现、版本与命令合同

### 2.1 T001 必须采集的事实

```bash
python --version
python -m pip --version
git --version
python -c "import platform; print(platform.platform()); print(platform.machine())"
python -c "import os; print(os.cpu_count())"
```

Linux 可追加：
```bash
uname -a
free -h
df -h .
```

Windows PowerShell 可追加：
```powershell
Get-ComputerInfo | Select-Object WindowsProductName,WindowsVersion,OsArchitecture
Get-PSDrive
```

记录：
- OS、CPU 架构、CPU 核数、内存、可用磁盘；
- Python、pip、Git 版本；
- 当前工作目录绝对路径；
- 浏览器版本（若使用浏览器截图）；
- 是否有现成免费模型平台可执行 Python 任务；
- 所有命令的原始 stdout / stderr 与退出码。

不得将历史 VM 环境当成本轮实测。未实测 Windows 时写 `WINDOWS_NOT_TESTED`。

### 2.2 技术栈版本策略

目标版本家族：
- Python 3.12.x
- pandas 2.x
- Pydantic 2.x
- Streamlit 1.x
- Plotly 6.x
- pytest 8.x

精确小版本由 T001 实测并锁定。使用 `pyproject.toml` 与 `requirements.lock`（或等价的可复现锁文件）；不依赖运行时下载模型或数据。所有第三方依赖必须有许可证清单。

### 2.3 标准安装与门禁命令

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements.lock
python -m pip check
python -m compileall -q src
python -m pytest -q
```

本地启动：
```bash
streamlit run src/basismatch/app.py --server.address 127.0.0.1 --server.port 8501
```

启动后只监听 loopback。若 Streamlit 默认 usage statistics 未关闭，视为隐私门禁失败。

---

## 3. 工作区布局与文件所有权

### 3.1 目标工作区

```text
P049-BasisMatch/
├── README.md
├── LICENSE
├── THIRD_PARTY_NOTICES.md
├── pyproject.toml
├── requirements.lock
├── .gitignore
├── .streamlit/
│   └── config.toml
├── schemas/
│   ├── basismatch.contract.v1.schema.json
│   └── basismatch.report.v1.schema.json
├── src/
│   └── basismatch/
│       ├── __init__.py
│       ├── models.py
│       ├── validation.py
│       ├── alignment.py
│       ├── contract_diff.py
│       ├── decimal_math.py
│       ├── dividends.py
│       ├── fx.py
│       ├── fees.py
│       ├── compounding.py
│       ├── attribution.py
│       ├── audit.py
│       ├── io.py
│       ├── presets.py
│       ├── ui_components.py
│       └── app.py
├── examples/
│   ├── BM-A/ ... BM-G/
│   └── expected/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── e2e/
│   └── oracle/
├── scripts/
│   ├── validate_presets.py
│   └── benchmark_runtime.py
├── docs/
│   ├── DATA_CONTRACT.md
│   ├── KNOWN_LIMITATIONS.md
│   └── ARCHITECTURE.md
└── evidence/
    ├── environment/
    ├── test_logs/
    ├── screenshots/
    ├── performance/
    └── hashes/
```

### 3.2 文件所有权矩阵

| 任务 | 唯一主要文件所有权 | 不得同时修改 |
|---|---|---|
| T001 | pyproject.toml、锁文件、目录骨架、环境记录 | 业务核心模块 |
| T002 | models.py、schemas/、examples/、presets.py | T003–T007 数学模块 |
| T003 | decimal_math.py | schema、UI |
| T004 | alignment.py、contract_diff.py | Decimal 公式模块 |
| T005 | dividends.py | FX、fees |
| T006 | fx.py | dividends、fees |
| T007 | fees.py、compounding.py、attribution.py | schema、UI |
| T008 | tests/oracle/、tests/unit/ 数学测试 | src/ 生产代码 |
| T009 | io.py、tests/integration/io | 数学模块 |
| T010 | app.py、ui_components.py 的基础 UI | 核心计算模块 |
| T011 | 图表组件、样式、UI 图表测试 | models.py / audit.py |
| T012 | 集成修复文件（先列出变更申请） | 未经授权的核心公式变更 |
| T013 | `evidence/review/` 审查报告 | 生产源码；审查者不直接修复 |
| T014 | README、docs、LICENSE、NOTICE、打包脚本、发布清单 | 未审查的算法修改 |

同一文件的所有权转移必须在 Muse 任务板记录。禁止两个会话并发写同一文件。

---

## 4. 核心接口契约（冻结）

### 4.1 关键枚举

```python
ReturnBasis = Literal["price", "gross_total", "net_total"]
FeeBasis = Literal["gross", "net"]
Verdict = Literal[
    "MATCH_DECLARED",
    "RECONCILED",
    "MISMATCH_UNRESOLVED",
    "UNKNOWN",
    "INVALID",
]
```

### 4.2 数据字段

CSV 必须含：
```text
date,series_id,period_return
```

可选组件：
```text
price_return,gross_dividend_yield,withholding_tax_rate,
fx_rate_start,fx_rate_end,fee_drag
```

`contract.json` 至少声明：
- `schema` = `basismatch.contract/1`
- `frequency` = `daily`
- `date_semantics` = `period_end`
- `calendar_policy` = `exact`
- `base_currency`
- `target.return_basis`
- `target.fee_basis`
- `target.compounding` = `geometric`
- `series.strategy` 和 `series.benchmark` 的 return_basis、fee_basis、currency、calendar_id、valuation_cutoff、source_name。

### 4.3 核心接口

**修订记录:** 2026-12-13 — R1 P3 alignment; no behavioral change. `normalize_series` 返回单序列 `NormalizedSeriesRow`；`pair_normalized` 配对后生成 `NormalizedRow`。

```python
def audit_bundle(bundle: AuditBundle) -> AuditResult: ...

def normalize_series(
    rows: list[ReturnRow],
    contract: SeriesContract,
    target: AuditTarget,
    base_currency: str,
) -> list[NormalizedSeriesRow]: ...

def pair_normalized(
    strategy_rows: list[NormalizedSeriesRow],
    benchmark_rows: list[NormalizedSeriesRow],
) -> list[NormalizedRow]: ...

def build_waterfall(
    strategy: SeriesInput,
    benchmark: SeriesInput,
    target: AuditTarget,
) -> list[WaterfallStep]: ...
```

规则：
- 核心模块不导入 Streamlit。
- I/O 只负责 parse / serialize，不在 I/O 中复制数学公式。
- UI 不实现任何收益公式。
- 核心 Decimal 运算不得调用 `float()`。
- 报告中的数值以十进制字符串序列化。
- 不能从 `^DJI`、`Adj Close` 或 ticker 字符串推断收益口径。

### 4.4 裁决逻辑优先级

1. 结构错误、重复日期、无效数值 -> `INVALID`。
2. 关键元数据缺失/含糊 -> `UNKNOWN`。
3. 日期集合不相等或估值时点不一致 -> `MISMATCH_UNRESOLVED`，除非用户已按同一日历/估值时点重采样。
4. 所有关键声明一致 -> `MATCH_DECLARED`；没有组件时 evidence_level 必须写 `declaration_only`。
5. 声明不同但组件齐全、源序列可重建且误差 <= `1e-10` -> `RECONCILED`。
6. 声明不同但缺少分红/税/FX/费用组件 -> `MISMATCH_UNRESOLVED`，必须列出缺失证据。
7. 源收益与声明组件重建结果矛盾且超过容差 -> `INVALID` 或明确的 `MISMATCH_UNRESOLVED`，不得继续给出无条件可比结论。

---

## 5. 原子任务卡

所有任务卡都必须包含 TASK_ID、目标、输入、输出、禁止修改文件、验收命令、预期证据、完成定义和失败回退。每张卡均开新会话。下面的模型工种是能力类型，不指定模型名称；Muse 只能从自己已实测可用的免费模型清单选择。

### P049-T001 — 环境发现与工程骨架（3h）

- **目标：** 探测真实 VM，建立 Python 项目骨架和可复现依赖锁。
- **输入：** 本计划 §0–§3；当前空工作区。
- **输出：** `pyproject.toml`、锁文件、目录骨架、`evidence/environment/T001_ENV.md`。
- **禁止修改：** 任何业务算法、数据 schema、UI 功能。
- **验收命令：** `python --version`、`python -m pip check`、`python -m compileall -q src`。
- **预期证据：** 环境原始输出、依赖锁、命令退出码、commit。
- **完成定义：** Python 环境可复现，最小项目可导入；当前 OS 与资源真实记录。
- **失败回退：** 先缩小依赖，不升级到收费服务；环境不可用则 BLOCKED，不得假报。

### P049-T002 — Schema、契约模型与合成场景（4h）

- **目标：** 冻结 Pydantic 类型、JSON Schema、CSV 字段和 BM-A—BM-G fixtures。
- **输入：** 项目书 §5、§7、§10。
- **输出：** `models.py`、`schemas/`、`examples/`、`presets.py`。
- **禁止修改：** `decimal_math.py`、`dividends.py`、`fx.py`、`fees.py`、UI。
- **验收命令：** `python -m pytest -q tests/unit/test_schema.py tests/unit/test_presets.py`。
- **预期证据：** schema 校验日志、7 个场景的输入哈希与预期状态。
- **完成定义：** 所有必填字段、枚举、单位、限制和失败样本均机器可校验。
- **失败回退：** 若 schema 过宽，按项目书收紧；不得临时增加第三条序列或非日频。

### P049-T003 — Decimal 数学底座（8h）

- **目标：** 实现 Decimal parse、精度、容差、几何累计与算术诊断基础函数。
- **输入：** T002 已合并契约；项目书 §6。
- **输出：** `decimal_math.py`、基础数值测试。
- **禁止修改：** schema、UI、I/O。
- **验收命令：** `python -m pytest -q tests/unit/test_decimal_math.py`。
- **预期证据：** 手算样本、精度测试、无 float 核心路径扫描结果。
- **完成定义：** 公式与项目书一致；`Decimal` 输入输出稳定；错误值 fail-closed。
- **失败回退：** 暂停下游，独立数学审查后重做；不得以 float 快速替代。

### P049-T004 — 日期对齐与契约差异（4h）

- **目标：** 实现 exact date set、calendar/valuation 检查、mismatch matrix 与裁决状态。
- **输入：** T002 schema、T003 Decimal 基础。
- **输出：** `alignment.py`、`contract_diff.py`、裁决测试。
- **禁止修改：** 分红、FX、fee 公式模块。
- **验收命令：** `python -m pytest -q tests/unit/test_alignment.py tests/unit/test_contract_diff.py`。
- **预期证据：** 缺日、重复日、估值时点不一致、字段缺失的状态输出。
- **完成定义：** 无静默取交集、填充或推断；5 种状态可稳定区分。
- **失败回退：** 先拒绝复杂日期场景，不引入自动日历引擎。

### P049-T005 — 分红与预提税归一（5h）

- **目标：** 实现 PR / Gross TR / Net TR 的 MVP 近似公式及组件核对。
- **输入：** T002、T003、T004 已合并。
- **输出：** `dividends.py`、分红与 withholding 测试。
- **禁止修改：** FX、fees、UI。
- **验收命令：** `python -m pytest -q tests/unit/test_dividends.py`。
- **预期证据：** PR 不含分红、Gross TR 加 gross yield、Net TR 扣 withholding 的逐期手算日志。
- **完成定义：** 公式、单位、除息日简化边界写进 docstring 与测试。
- **失败回退：** 不实现特殊分红或国家税率矩阵；对不支持输入返回明确状态。

### P049-T006 — FX 归一（4h）

- **目标：** 实现固定报价方向的本币到基准币种转换。
- **输入：** T002、T003、T004。
- **输出：** `fx.py`、FX 测试。
- **禁止修改：** 分红、费用、UI。
- **验收命令：** `python -m pytest -q tests/unit/test_fx.py`。
- **预期证据：** base/local 汇率方向正反例、缺失 FX、非正 FX 拒绝日志。
- **完成定义：** 使用 `(1+r_local)*(fx_end/fx_start)-1`；不自动猜报价方向。
- **失败回退：** 仅支持已声明的 `base_per_local`；不兼容的报价返回 UNKNOWN/UNRESOLVED。

### P049-T007 — 费用、复利与 waterfall（5h）

- **目标：** 实现 fee drag、几何累计、源 arithmetic summary 检查及固定顺序归因。
- **输入：** T003–T006。
- **输出：** `fees.py`、`compounding.py`、`attribution.py`。
- **禁止修改：** schema、UI、外部数据接口。
- **验收命令：** `python -m pytest -q tests/unit/test_fees.py tests/unit/test_compounding.py tests/unit/test_attribution.py`。
- **预期证据：** 费用正负方向、几何与算术差异、waterfall 残差 <= `1e-10`。
- **完成定义：** waterfall 每步可复算，明确固定顺序与顺序依赖。
- **失败回退：** 若 waterfall 超预算，先保留精确的顺序归因，删除额外动画而非删数学核验。

### P049-T008 — 独立 Oracle 与属性测试（8h）

- **目标：** 由独立实现验证生产公式，不复用生产函数。
- **输入：** T003–T007 已合并代码与项目书公式。
- **输出：** `tests/oracle/reference_impl.py`、固定种子生成器、至少 200 组样本测试。
- **禁止修改：** `src/basismatch/` 生产源码。
- **验收命令：** `python -m pytest -q tests/oracle tests/unit`。
- **预期证据：** oracle 版本、固定 seed、样本数量、逐项误差摘要、退出码。
- **完成定义：** 至少 200 组随机/组合样本全部一致；独立实现不 import 生产 math / normalize 模块。
- **失败回退：** 发现差异时新开修复任务回到对应核心模块；Oracle 不得为通过测试而改成调用生产函数。

### P049-T009 — CSV / JSON 导入导出（5h）

- **目标：** 实现 `returns.csv` + `contract.json` 导入、schema 校验和报告/归一化 CSV 导出。
- **输入：** T002 schema、T004–T008 接口。
- **输出：** `io.py`、I/O 集成测试、模板文件。
- **禁止修改：** 核心公式、UI。
- **验收命令：** `python -m pytest -q tests/integration/test_io.py`。
- **预期证据：** round-trip 文件哈希、错误输入示例、报告 schema 校验。
- **完成定义：** 同一输入得到稳定报告；不记录绝对用户路径；不静默删行。
- **失败回退：** 暂不支持额外 CSV 列或自动格式猜测；只支持冻结 schema。

### P049-T010 — Streamlit 基础 UI（7h）

- **目标：** 完成导入、模板下载、合成场景、双契约卡、差异矩阵与裁决状态。
- **输入：** T002、T004、T008、T009。
- **输出：** `app.py`、`ui_components.py` 基础组件。
- **禁止修改：** Decimal 核心和 schema。
- **验收命令：** `python -m pytest -q tests/e2e/test_app_flow.py`；本地启动后浏览器 smoke。
- **预期证据：** 至少 3 张界面截图：初始、MISMATCH、RECONCILED。
- **完成定义：** 主流程可操作，错误状态清楚，旧结果在输入变化后标 stale。
- **失败回退：** 删除动画和装饰；保留清楚的定义卡、差异和导出。

### P049-T011 — 曲线、waterfall 与证据视图（5h）

- **目标：** 完成原始/归一曲线、waterfall、最早差异日期和导出入口。
- **输入：** T010 UI、T007 attribution、T009 report。
- **输出：** 图表组件、图表测试、截图。
- **禁止修改：** 数学与裁决逻辑。
- **验收命令：** `python -m pytest -q tests/e2e/test_charts.py`。
- **预期证据：** BM-A、BM-C、BM-G 图表截图；图表数值与 JSON 报告对照。
- **完成定义：** 图表不隐藏关键文字，waterfall 总和与最终 spread 对得上。
- **失败回退：** 保留静态表格和可下载报告；不牺牲数学正确性。

### P049-T012 — 集成、端到端、隐私与性能（5h）

- **目标：** 对完整应用执行回归、端到端、隐私与性能验证。
- **输入：** T001–T011 全部合并的候选 commit。
- **输出：** `evidence/test_logs/`、`evidence/performance/`、`evidence/screenshots/`。
- **禁止修改：** 未经任务申请不得直接修改生产代码。
- **验收命令：**
  ```bash
  python -m compileall -q src
  python -m pip check
  python -m pytest -q
  python scripts/validate_presets.py
  python scripts/benchmark_runtime.py
  ```
- **预期证据：** 原始日志、退出码、10k 行基准、网络/遥测检查、E2E 记录。
- **完成定义：** 核心门槛全部通过；记录真实环境和性能。
- **失败回退：** 创建明确的 P049-FIX-* 新任务卡，不在集成任务中暗改算法。

### P049-T013 — 独立代码与规格审查（4h）

- **目标：** 由独立审查模型/会话逐文件审查核心代码、公式、输入边界、隐私和交付结构。
- **输入：** 候选 commit、项目书、计划书、`REVIEW_INDEX.md`。
- **输出：** `evidence/review/REVIEW_REPORT.md`、逐文件审查清单。
- **禁止修改：** 审查会话不得直接编辑源码；发现问题转独立修复任务。
- **验收命令：** 审查报告结构校验；所有 P0/P1 必须关闭后复审。
- **预期证据：** 审查覆盖文件数、文件路径、commit、问题 ID、复现方法、关闭证据。
- **完成定义：** P0=0、P1=0；P2/P3 有影响说明和后续安排。
- **失败回退：** 对每个阻断项新开 FIX 任务，再由不同会话复审。

### P049-T014 — 文档、打包与发布证据（3h）

- **目标：** 完成 README、许可证、依赖声明、源包、清单、哈希和审查包。
- **输入：** T012 实测证据、T013 审查通过版本。
- **输出：** `SOURCE.zip`、`MANIFEST.sha256`、`REVIEW_INDEX.md`、`REVIEW_PACK_01.md`、发布清单。
- **禁止修改：** 未经修复/审查任务不得改动核心业务逻辑。
- **验收命令：**
  ```bash
  python -m pytest -q
  python -m pip check
  sha256sum -c MANIFEST.sha256
  ```
  Windows 环境使用 PowerShell 对应哈希核对命令。
- **预期证据：** ZIP 文件数/字节数/SHA-256、逐文件清单、测试日志、截图、依赖许可清单。
- **完成定义：** 交付包可解压、可离线启动、哈希可核验、Review Pack 覆盖核心源码。
- **失败回退：** 打包问题修复后重建 manifest；任何重打包必须重新计算全部哈希。

---

## 6. 测试与独立审查策略

### 6.1 数学单元测试

- `price`：不计分红。
- `gross_total`：加 gross dividend yield。
- `net_total`：gross dividend yield 扣 withholding。
- gross/net fee：按期初 NAV fee drag 加减。
- FX：`base_per_local` 正确方向、反向错误、缺值、非正值。
- geometric：`prod(1+r)-1`。
- arithmetic：`sum(r)` 只作诊断。
- waterfall：固定顺序，所有 effect 总和与 spread delta 一致。
- tolerance：边界内通过，边界外拒绝。

### 6.2 输入与契约测试

- duplicate date、日期乱序、缺失日期、日期集合不一致；
- 缺 currency、return_basis、fee_basis；
- unsupported frequency、date semantics；
- 缺 FX 起止值、缺 dividend yield、缺 withholding rate、缺 fee drag；
- 负 fee drag、错误税率、非正 FX、NaN / Infinity；
- 源收益与组件重建不一致；
- `MATCH_DECLARED` 不得被 UI 文案写成“已验证真实”。

### 6.3 独立 Oracle

- Oracle 放在 `tests/oracle/`，不得 import `src/basismatch/decimal_math.py`、`normalize.py` 或 `audit.py`。
- 用独立公式和固定 seed 生成至少 200 个案例。
- 生产与 Oracle 对照逐期收益、累计收益、FX、fee、dividend 和 waterfall。
- 记录 Python 版本、seed、样本数、误差上限、失败样本。

### 6.4 端到端测试

至少覆盖：
1. BM-F clean match -> `MATCH_DECLARED`。
2. BM-A 缺 dividend components -> `MISMATCH_UNRESOLVED`。
3. BM-A 组件齐全 -> `RECONCILED`，收益差距方向与手算一致。
4. BM-C 缺 FX -> unresolved；补齐 FX -> reconciled。
5. BM-G 综合场景 -> waterfall 可复算。
6. 修改文件后旧结果 stale。
7. 下载 JSON / CSV 后 schema 和数值一致。

### 6.5 性能与隐私

- 10,000 行/序列目标 <= 3 秒，基准环境由 T001 记录。
- 运行时网络请求 0；无外部字体/CDN/API。
- Streamlit usage stats 关闭。
- 用户 CSV 内容不得写入日志；异常日志只记录字段名和行号，不打印整行。
- 默认不写入用户主目录或固定缓存目录；导出只由用户主动触发。

---

## 7. 模型工种分配与协作规则

Muse 只从自己已实测可用的免费模型清单选择，不臆造模型名称、免费额度或账户。

建议工种：
- Python 工程构建：T001–T007、T009。
- 数学独立 Oracle：T008，必须与核心实现构建者使用不同模型或独立会话。
- UI 工程：T010–T011。
- 集成与性能：T012。
- 独立代码审查：T013，尽量不同模型。
- 文档与打包：T014。

每个任务新会话必须收到：
1. 当前 TASK_ID 与完整任务卡；
2. 项目书和本计划；
3. 唯一 base commit；
4. 该任务允许修改的文件列表；
5. 上游交接包和接口契约；
6. 验收命令、输出路径和失败回退。

不得把旧聊天链接当作任务输入的唯一来源。

---

## 8. 文件交接格式与 Git 规则

### 8.1 每个任务交接包

```text
handoffs/P049-T0XX/
  TASK_REPORT.md
  changed_files.txt
  commands.txt
  stdout.log
  stderr.log
  exit_codes.txt
  tests_summary.md
  commit.txt
  sha256_manifest.txt
  screenshots/ (若该任务负责 UI)
```

`TASK_REPORT.md` 必须包括：
- TASK_ID / base commit / resulting commit；
- 实际改动文件及原因；
- 未改文件确认；
- 测试命令与退出码；
- 预期证据路径；
- 未完成项；
- 已知限制；
- 回滚方法。

### 8.2 Git

- `main` 为已验收集成分支。
- 每个任务在独立 worktree/分支执行。
- 一张任务卡一个新会话、一个工作目录和唯一 base commit。
- 合并由集成 Agent 执行，Muse 只做门禁、协调和核验。
- 禁止强推覆盖已验收提交。
- 修复任务不得覆盖旧证据；保留每轮修复记录。
- 版本建议：规格 `1.0.0`；Python 包 `0.1.0`；schema `basismatch.contract/1`、`basismatch.report/1`。

---

## 9. 风险分级与止损

| 风险 | 等级 | 触发条件 | 处理 |
|---|---|---|---|
| 公式错误或错误方向 | P0 | Oracle 不一致、FX 方向反转、waterfall 不闭合 | 立即停止集成，独立复现并修复 |
| 错误地把声明当作真实证据 | P0 | UI/报告把 `MATCH_DECLARED` 说成已验证 | 阻断发布，修正文案和状态逻辑 |
| 静默删日期或补值 | P0 | 输入不一致却继续给出无条件 spread | 阻断发布 |
| 核心组件缺失仍输出 normalized result | P0 | 无 dividend/FX/fee 数据却自动猜测 | 阻断发布 |
| UI 小动画或样式不一致 | P2 | 不影响理解和数据正确性 | 可延期 |
| 非关键图表性能偏慢 | P2 | 核心 10k 行门槛仍满足 | 记录并优化 |
| 未实测 Windows | P2 | 当前 VM 仅 Linux | 诚实标记 NOT_TESTED |
| 真实用户价值未测 | P2 | 0 真人硬约束 | 记录为未验证，不阻止工程验收 |

不进行无限防御工程。以真实可触发的核心失败为主，低影响边角登记为非阻断。

---

## 10. 最终交付结构与发布清单

### 10.1 Google Drive 目录

```text
agent project auto/
└── P049-BasisMatch/
    ├── 01_specification/
    │   ├── PROJECT_BOOK.md
    │   ├── PROJECT_BOOK.docx
    │   ├── IMPLEMENTATION_PLAN.md
    │   └── IMPLEMENTATION_PLAN.docx
    ├── 02_tasks_and_handoffs/
    ├── 03_source/
    │   ├── SOURCE.zip
    │   ├── MANIFEST.sha256
    │   └── dependency-lock / SBOM
    ├── 04_tests_and_evidence/
    ├── 05_code_review/
    │   ├── REVIEW_INDEX.md
    │   └── REVIEW_PACK_01.md ...
    └── 06_release/
```

### 10.2 发布前核对清单

- [ ] 四份规格文件非空、章节一致、DOCX 可打开。
- [ ] 依赖版本锁定，MIT 与第三方许可证清单齐全。
- [ ] BM-A—BM-G 全部可复现。
- [ ] 核心 Decimal 公式由独立 Oracle 验证。
- [ ] `MATCH_DECLARED`、`RECONCILED`、`MISMATCH_UNRESOLVED`、`UNKNOWN`、`INVALID` 语义正确。
- [ ] 不存在自动猜测分红、FX、fee、日期或 compounding 的代码路径。
- [ ] UI 截图覆盖 clean / mismatch / reconciled。
- [ ] 本地网络为 0；遥测关闭；用户数据不写日志。
- [ ] pytest、E2E、性能、pip check 均有原始日志和退出码。
- [ ] README 能让新环境从锁文件启动。
- [ ] `SOURCE.zip`、文件数、字节数、SHA-256 与 manifest 一致。
- [ ] `REVIEW_INDEX.md` 与 `REVIEW_PACK_XX.md` 覆盖核心源码和配置。
- [ ] Muse 已核对 Drive 文件名、大小、哈希和发布包对应关系。
- [ ] ChatGPT 独立终审材料齐全；未 PASS 不发布完成通知。

---

## 11. 第一周动手步骤

### Day 1：先锁定输入契约，不做 UI

1. Muse 派发 T001，采集 VM 环境并冻结依赖版本。
2. 派发 T002，完成 `contract.json`、CSV schema 和 BM-A—BM-G 合成样本。
3. 由 Muse 验收：字段单位、枚举、状态机和样本哈希齐全后，才允许 T003 开始。

**当天必须产物：** 环境记录、锁文件、schema、7 组原始样本。

### Day 2：先做可复算核心

1. T003 实现 Decimal 计算底座。
2. T004 实现 exact date alignment 和 contract mismatch。
3. 用手算样本校验几何复利和 `MATCH_DECLARED / UNKNOWN / INVALID`。

**当天必须产物：** 核心类型、裁决逻辑、单元测试日志。

### Day 3：分红与税

1. T005 实现 PR / Gross TR / Net TR。
2. 覆盖 withholding 0%、15%、30% 及缺字段。
3. 逐期检查源 `period_return` 与组件重建值。

**当天必须产物：** 分红/预提税公式测试与反例报告。

### Day 4：FX、费用和复利归因

1. T006 实现 `base_per_local` FX 起止汇率转换。
2. T007 实现 fee drag、geometric compounding、waterfall。
3. 核验 waterfall 闭合残差 <= `1e-10`。

**当天必须产物：** FX、fee、compounding、attribution 测试日志。

### Day 5：独立数学验收

1. T008 由不同模型/会话建立独立 Oracle。
2. 至少 200 组固定 seed 样本逐期比对。
3. Muse 对照 7 个固定场景的预期裁决与差额方向。
4. 只有 S0/S1/S2 数学门槛通过，第二周才进入 UI。

**当天必须产物：** Oracle 报告、误差摘要、首周阶段门禁结论。

---

## 12. Muse 开工任务包（可直接派发）

```text
PROJECT_ID: P049
PROJECT: BasisMatch / 收益同口径
SPEC_VERSION: 1.0.0
BASELINE_HOURS: 70
HARD_CAP_HOURS: 88
CASH_BUDGET: 0
HUMAN_PARTICIPANTS: 0
RUNTIME_LLM: forbidden
NETWORK_AT_RUNTIME: forbidden
TELEMETRY: forbidden
LICENSE: MIT

OWNER_PROXY:
  Muse = scheduling, dependency tracking, gates, evidence verification, Drive archive
  Muse MUST NOT write business code or tests

FIRST_TASK:
  TASK_ID: P049-T001
  Goal: discover actual VM environment and create reproducible Python project skeleton
  Input: PROJECT_BOOK.md 1.0.0 + IMPLEMENTATION_PLAN.md 1.0.0
  Output: pyproject.toml, requirements.lock, initial project tree, evidence/environment/T001_ENV.md
  Forbidden: business formulas, UI implementation, external API, paid service, runtime LLM
  Acceptance: python version, pip check, compileall, exact environment record
  Evidence: raw logs, exit codes, commit, changed_files.txt, SHA256 manifest
  Definition_of_Done: Muse independently verifies all evidence and accepts T001
  Rollback: revert T001 branch; do not start T002 until environment is reproducible
```

**计划书结束。**
