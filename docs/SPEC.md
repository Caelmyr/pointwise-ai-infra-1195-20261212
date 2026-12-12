# 去重模型评估接口

## 分数和证据

整数分值 0 至 1000。分数达到阈值时进入复审。桶由 `[起点, 终点, 数量]` 表示，起点包含，终点外排，覆盖整个分数域。每个模型内的碎片使用相同桶边，模型间可不同。一个碎片 ID 重送相同内容时只计一次，冲突内容导致导入失败。数量可以是零。

活动对象有 `campaign`、`anchor`、`low`、`high`、`reference` 和 `challenger`。模型对象有 `model`、`population`、`fold` 和 `fragments`，每个碎片由 `id` 和 `bins` 组成。两套模型提交的是同一份核验正样本，人口摘要、评估折和总数必须一致。两套模型可独立打包碎片，碎片 ID 无需对应。不同导出必须使用不同活动 ID。

`diagnose` 和 `GET /diagnosis` 返回请求阈值的诊断。共同桶边显示两个模型的确切命中和召回，折内无有效样本时标记 `empty_population`。遇到普通非共同桶边时固定诊断标记 `unresolved`。比例字段采用精确分数字符串，例如 `11/20`。诊断的范围受活动配置约束。

### 粗桶区间证据

桶 `[lo, hi)` 内只有数量 `n`，阈值 `t` 落在桶内部时，这 `n` 个样本在阈值两侧如何划分未知，因此单模型命中数只能给区间 `[tail-n, tail]`（`tail` 为该桶起到域末的质量）；共同桶边给退化的单点区间。两模型独立组合后，召回增益的保守下界为 `(challenger 下界 - reference 上界)/population`，上界同理。

`interval` 和 `GET /interval` 对每个请求阈值返回 `status`（`exact`/`bounded`/`empty_population`）、两模型的命中区间 `reference_hits`、`challenger_hits`、`gain_min`、`gain_max`；精确点另给 `gain`。粗桶点可附 `illustrative_midpoint_gain`，该字段只是桶中点示意，明确不可作为兑现保证，凭证永远不得使用它。顺序、分片、重复和碎片大小不改变结论（见 `data/dupe-q-shard.json`）。

`promise` 预览整段 `[low, high]` 内每个整数阈值 `gain_min` 的最小值，即整段统一可兑现的 `uniform_gain`，并列出取得该值的 `worst_thresholds` 与段内全部精确点；预览不占用签发槽。空人口折无法承诺，返回 `empty_population` 错误。范围越出活动 `low`/`high` 或上下界颠倒均拒绝。

## 发布与续查

| 方法和路径 | 参数 | 返回 |
| --- | --- | --- |
| `GET /healthz` | 无 | 进程状态 |
| `GET /routes` | 无 | 方法与路由目录 |
| `POST /evidence` | 完整的活动对象 | 活动概要、规范证据指纹和是否首次存储 |
| `GET /inspection` | `campaign`，可选 `site` | 证据、诊断覆盖、发行凭证和站点配置 |
| `GET /diagnosis` | `campaign`、逗号分隔的 `thresholds` | 按请求顺序去重后的共同桶边诊断 |
| `GET /interval` | `campaign`、逗号分隔的 `thresholds` | 按请求顺序去重后的保守增益区间 |
| `POST /issue` | `campaign` | 固定锚点（窄范围点）凭证 |
| `POST /issue-range` | `campaign`、`low`、`high` | 整段统一承诺的范围凭证 |
| `POST /site` | `campaign`、`site`、`threshold`、`minimum_gain`、`expected_revision` | 新配置 |
| `POST /deploy` | `campaign`、`site`、`request` | 发布结果 |
| `GET /receipt` | `campaign`、`site`、`request` | 原始发布回执 |
| `GET /journal` | 可选 `stream`、`after`、`limit` | 按顺序浏览持久化活动 |

凭证分两类：点凭证 `kind="point"`，作用域 `[anchor, anchor]`，增益为锚点精确增益；范围凭证 `kind="range"`，作用域为签发的整数区间 `scope=[low, high]`，增益为该段 `uniform_gain`（保守下界，允许为 0，负数拒绝签发）。两类凭证都绑定证据指纹、两模型名称、活动与统一增益，凭证编号含证据前缀（范围凭证另附 `r{low}-{high}`）。同一批证据只允许一次中央签发：已存在凭证时，重复同型点签发读回原对象，改发另一型或改范围以冲突拒绝。

### 站点范围门岗

部署请求读取站点当前阈值与最低增益，先检查当前阈值是否落在凭证实际 `scope` 内，再比较凭证统一增益与站点最低增益：

- 无凭证：`missing_certificate`，继续在用模型；
- 阈值越出凭证作用域：`outside_certificate_scope`，继续在用模型（回执带 `fallback_model` 与 `certificate_scope`），旧成功记录不构成新阈值的授权；
- 统一增益低于站点要求：`below_minimum_gain`，继续在用模型；
- 两条都满足：采用候选模型，范围凭证按站点当前阈值执行（`range_release`），点凭证按锚点执行（`anchor_release`）。

最低收益使用 0 至 1 的精确分数或十进制字符串。站点创建时给 `expected_revision=0`，后续提交提供读到的当前修订。业务拒绝给一个仍可追查的回执。无法执行的请求以 JSON 的 `error` 字段报告，例如找不到活动、配置修订陈旧、或者锚点无法签发。签发或导入重复调用读回已有业务对象。
