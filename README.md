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

## HTTP

```bash
PYTHONPATH=src python3 -m dedup_scope --db rollout.db serve --port 8080
```

`GET /routes` 列出全部路由。`POST /evidence` 接收完整评估导出，`POST /issue` 接收活动 ID，`POST /site` 更新站点设置，`POST /deploy` 生成发布回执。字段和出错行为见 [规格](docs/SPEC.md)。

## 可选容器

```bash
docker compose up -d --build
docker compose down
```

服务本机端口为 24334，持久化发行日志保存在命名卷中。停服务后仍可再次挂载读取。
