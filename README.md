# 去重队列评估与上线台

## 本地运行

从项目目录用 Python 3.11 运行。只需标准库。

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m dedup_scope demo
PYTHONPATH=src python3 -m dedup_scope bench --rounds 20 --fragments 32
PYTHONPATH=src python3 -m dedup_scope fuzz --seed 43 --cases 75
```

评估折只包含人工确认的重复文本对。两套模型各自提交脱敏的分数区间计数，发布员在评估锚点比较它们触发复审的比例。签发记录由站点发布请求消费，SQLite 日志保存配置和曾经收到的回执。

## 发布流程

```bash
export PYTHONPATH=src
python3 -m dedup_scope --db rollout.db import data/dupe-q.json
python3 -m dedup_scope --db rollout.db diagnose dupe-q 500 501 700 800
python3 -m dedup_scope --db rollout.db configure dupe-q north 500 1/3 --expected 0
python3 -m dedup_scope --db rollout.db issue dupe-q
python3 -m dedup_scope --db rollout.db deploy dupe-q north release-01
python3 -m dedup_scope --db rollout.db receipt dupe-q north release-01
```

固定阈值发行时，已签发的凭证指定实际使用的阈值。样本中的锚点为 500，候选模型比在用模型多召回 55 个确认重复样本。各站点可查当前配置或上一版配置，发布记录永远按请求 ID 读回。查询 `shared`、`window`、`audit` 和 `journal` 可查看计算覆盖和业务过程。

## 粗桶区间证据与整段承诺

桶内只提供数量，因此非共同桶边的阈值无法给出精确点值，只能给出仍可证的命中区间与保守召回增益下界（`gain_min`/`gain_max`）。桶中点只作为明确标注的 `illustrative_midpoint_gain` 提示，永远不是可兑现的保证。锚点 500 是两套模型的共同桶边，精确增益为 11/20；阈值 501 落入粗桶后，整段可保证的最低值降到 1/20；700 的保守值仍为 2/5，701 的最差情形为 0。

```bash
export PYTHONPATH=src
# 每个阈值的保守增益区间（共同桶边给精确值，粗桶给可证范围）
python3 -m dedup_scope --db rollout.db interval dupe-q 500 501 700 701 800
# 只预览整段 [500,800] 能统一兑现的承诺，不占用签发槽
python3 -m dedup_scope --db rollout.db promise dupe-q 500 800
# 把唯一的中央凭证签成整段范围承诺（与 issue 互斥，一批证据只能签发一次）
python3 -m dedup_scope --db rollout.db issue-range dupe-q 500 800
```

`data/dupe-q-shard.json` 是同一人口的另一种分片/乱序/幂等重送打包，合并后的桶与 `dupe-q` 完全一致，区间诊断与整段承诺必须得到相同结论。

### 两种上线承诺（择一交付，无策略开关）

一批证据只允许一次中央签发，业务上有两种承诺，本台分别用独立命令交付：

- **窄范围（策略一，`issue`，默认锚点工作流）**：凭证只覆盖锚点 500、增益 11/20。优先站点（要求 ≥1/3）可上线；普通站点把阈值从 500 调到 700 后，新发布请求因 `outside_certificate_scope` 被拒并继续使用在用模型，旧 500 回执仍按原阈值/模型/增益读回。复跑：`python3 -m dedup_scope demo-scope`。
- **宽范围（策略二，`issue-range 500 800`）**：整段统一承诺下界为 0。普通站点可在范围内把阈值调到 700 并继续上线（按 0 增益承诺）；优先站点因 0 < 1/3 收到 `below_minimum_gain`，继续使用在用模型。复跑：`python3 -m dedup_scope demo-range`。

部署端独立检查凭证的**实际作用范围**：先判定站点当前阈值是否落在凭证 `scope` 内，再比较统一增益与站点最低要求。旧站点成功记录不会被当作新阈值的授权；同一站点同一请求标识的重送返回原回执，站点后续调阈值不追改历史回执。重开进程后凭证、站点配置和回执均可冷读。

## HTTP

```bash
PYTHONPATH=src python3 -m dedup_scope --db rollout.db serve --port 8080
```

`GET /routes` 列出全部路由。`POST /evidence` 接收完整评估导出，`POST /issue` 接收活动 ID 签发锚点凭证，`POST /issue-range` 接收活动 ID 与 `low`/`high` 签发整段范围承诺，`GET /interval` 返回各阈值的保守增益区间，`POST /site` 更新站点设置，`POST /deploy` 生成发布回执。字段和出错行为见 [规格](docs/SPEC.md)。

## 可选容器

```bash
docker compose up -d --build
docker compose down
```

服务本机端口为 24334，持久化发行日志保存在命名卷中。停服务后仍可再次挂载读取。
