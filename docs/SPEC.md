# 去重模型评估接口

## 分数和证据

整数分值 0 至 1000。分数达到阈值时进入复审。桶由 `[起点, 终点, 数量]` 表示，起点包含，终点外排，覆盖整个分数域。每个模型内的碎片使用相同桶边，模型间可不同。一个碎片 ID 重送相同内容时只计一次，冲突内容导致导入失败。数量可以是零。

活动对象有 `campaign`、`anchor`、`low`、`high`、`reference` 和 `challenger`。模型对象有 `model`、`population`、`fold` 和 `fragments`，每个碎片由 `id` 和 `bins` 组成。两套模型提交的是同一份核验正样本，人口摘要、评估折和总数必须一致。两套模型可独立打包碎片，碎片 ID 无需对应。不同导出必须使用不同活动 ID。

`diagnose` 和 `GET /diagnosis` 返回请求阈值的诊断。共同桶边显示两个模型的确切命中和召回，折内无有效样本时标记 `empty_population`。遇到普通非共同桶边时固定诊断标记 `unresolved`。比例字段采用精确分数字符串，例如 `11/20`。诊断的范围受活动配置约束。

## 发布与续查

| 方法和路径 | 参数 | 返回 |
| --- | --- | --- |
| `GET /healthz` | 无 | 进程状态 |
| `GET /routes` | 无 | 方法与路由目录 |
| `POST /evidence` | 完整的活动对象 | 活动概要、规范证据指纹和是否首次存储 |
| `GET /inspection` | `campaign`，可选 `site` | 证据、诊断覆盖、发行凭证和站点配置 |
| `GET /diagnosis` | `campaign`、逗号分隔的 `thresholds` | 按请求顺序去重后的诊断 |
| `POST /issue` | `campaign` | 固定锚点凭证 |
| `POST /site` | `campaign`、`site`、`threshold`、`minimum_gain`、`expected_revision` | 新配置 |
| `POST /deploy` | `campaign`、`site`、`request` | 发布结果 |
| `GET /receipt` | `campaign`、`site`、`request` | 原始发布回执 |
| `GET /journal` | 可选 `stream`、`after`、`limit` | 按顺序浏览持久化活动 |

最低收益使用 0 至 1 的精确分数或十进制字符串。站点创建时给 `expected_revision=0`，后续提交提供读到的当前修订。业务拒绝给一个仍可追查的回执。无法执行的请求以 JSON 的 `error` 字段报告，例如找不到活动、配置修订陈旧、或者锚点无法签发。签发或导入重复调用读回已有业务对象。
